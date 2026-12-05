param(
    [int]$Port = 8080,
    [ValidateSet('', 'tech', 'zavere', 'srbija', 'x-bookmarks')]
    [string]$Galaxy = '',
    [switch]$NoBrowser,
    [switch]$Rebuild
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$BaseDir = $PSScriptRoot
$LogDir = Join-Path $BaseDir 'logs'
New-Item -ItemType Directory -Path $LogDir -Force | Out-Null

$PidFile = Join-Path $LogDir 'server.pid'
$ServerLog = Join-Path $LogDir 'server.log'
$StdoutLog = Join-Path $LogDir 'server_stdout.log'
$StderrLog = Join-Path $LogDir 'server_stderr.log'

function Test-PortFree {
    param([int]$TargetPort)

    $listeners = Get-NetTCPConnection -LocalPort $TargetPort -State Listen -ErrorAction SilentlyContinue
    if ($listeners) {
        return $false
    }

    $v4Listener = $null
    try {
        $v4Listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $TargetPort)
        $v4Listener.Start()
    }
    catch {
        return $false
    }
    finally {
        if ($v4Listener) {
            try { $v4Listener.Stop() } catch {}
        }
    }

    if ([System.Net.Sockets.Socket]::OSSupportsIPv6) {
        $v6Listener = $null
        try {
            $v6Listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::IPv6Loopback, $TargetPort)
            $v6Listener.Start()
        }
        catch [System.Net.Sockets.SocketException] {
            $errCode = $_.Exception.SocketErrorCode
            if ($errCode -ne [System.Net.Sockets.SocketError]::AddressFamilyNotSupported -and
                $errCode -ne [System.Net.Sockets.SocketError]::ProtocolNotSupported -and
                $errCode -ne [System.Net.Sockets.SocketError]::NetworkUnreachable) {
                return $false
            }
        }
        catch {
            return $false
        }
        finally {
            if ($v6Listener) {
                try { $v6Listener.Stop() } catch {}
            }
        }
    }

    return $true
}

function Get-ResponseBodyLength {
    param($Response)

    if ($null -eq $Response) {
        return 0
    }
    if ($Response.RawContentLength -gt 0) {
        return [int64]$Response.RawContentLength
    }
    if ($null -ne $Response.Content) {
        return [int64]$Response.Content.Length
    }
    return 0
}

Push-Location -LiteralPath $BaseDir

try {
    $env:PYTHONUTF8 = '1'
    $env:PYTHONDONTWRITEBYTECODE = '1'

    $hasRawJson = (Test-Path (Join-Path $BaseDir 'raw')) -and (@(Get-ChildItem -Path (Join-Path $BaseDir 'raw') -Filter '*.json' -File -ErrorAction SilentlyContinue).Count -gt 0)
    $hasMasterMd = (Test-Path (Join-Path $BaseDir 'sources')) -and (@(Get-ChildItem -Path (Join-Path $BaseDir 'sources') -Filter 'MASTER_*.md' -File -ErrorAction SilentlyContinue).Count -gt 0)
    $hasWebExportMd = (Test-Path (Join-Path $BaseDir 'exports')) -and (@(Get-ChildItem -Path (Join-Path $BaseDir 'exports') -Filter 'WEB_BOOKMARKS_*.md' -File -ErrorAction SilentlyContinue).Count -gt 0)
    $shouldRebuild = $Rebuild -or $hasRawJson -or $hasMasterMd -or $hasWebExportMd

    if ($shouldRebuild) {
        Write-Host "==============================================" -ForegroundColor Cyan
        Write-Host " TVTR 2D Neon Mind-Map - Generisanje grafa..." -ForegroundColor Cyan
        Write-Host "==============================================" -ForegroundColor Cyan

        & python scripts/build_graph.py
        if ($LASTEXITCODE -ne 0) {
            throw "Greska pri izvrsavanju scripts/build_graph.py (kod: $LASTEXITCODE)"
        }

        Write-Host "----------------------------------------------"
        Write-Host " TVTR 3D Mind-Map - Generisanje Web & Nauka grafa..." -ForegroundColor Cyan

        $webGalaxyOutput = & python scripts/build_web_galaxy.py
        if ($null -ne $webGalaxyOutput) {
            $webGalaxyOutput | ForEach-Object { Write-Host $_ }
        }
        if ($LASTEXITCODE -ne 0) {
            throw "Greska pri izvrsavanju scripts/build_web_galaxy.py (kod: $LASTEXITCODE)"
        }
        if (($webGalaxyOutput -join "`n") -match 'source_found\s*=\s*false') {
            Write-Host "Napomena: Ulazni MASTER_*.md fajl nije pronadjen (source_found=false); druga galaksija ce koristiti prazan graf." -ForegroundColor Yellow
        }
    }
    else {
        Write-Host "==============================================" -ForegroundColor Cyan
        Write-Host " Koristim pre-generisani demo dataset u visualizer\data\ (dodaj fajlove u raw\ ili pokreni sa -Rebuild za sopstvene podatke)." -ForegroundColor Cyan
        Write-Host "==============================================" -ForegroundColor Cyan
    }

    Write-Host "----------------------------------------------"

    # Step 2: Check logs/server.pid and listening connections on $Port; stop stale visualizer servers
    $candidatePids = New-Object System.Collections.Generic.HashSet[int]

    if (Test-Path $PidFile) {
        $rawPid = (Get-Content -Path $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
        if ($null -ne $rawPid) {
            $parsedPid = 0
            if ([int]::TryParse($rawPid.Trim(), [ref]$parsedPid) -and $parsedPid -gt 0) {
                $null = $candidatePids.Add($parsedPid)
            }
        }
    }

    $portListeners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    foreach ($conn in $portListeners) {
        if ($conn.OwningProcess -gt 0) {
            $null = $candidatePids.Add([int]$conn.OwningProcess)
        }
    }

    $stoppedVisualizer = $false
    foreach ($procId in $candidatePids) {
        $cimProc = Get-CimInstance Win32_Process -Filter "ProcessId = $procId" -ErrorAction SilentlyContinue
        if ($cimProc -and $cimProc.CommandLine -match 'http\.server|serve_visualizer\.py') {
            Write-Host "Zaustavljam postojeci visualizer proces (PID $procId)..." -ForegroundColor Yellow
            Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
            $stoppedVisualizer = $true
        }
    }

    if ($stoppedVisualizer) {
        for ($waitIdx = 0; $waitIdx -lt 20; $waitIdx++) {
            $stillListening = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
            if (-not $stillListening) {
                break
            }
            Start-Sleep -Milliseconds 100
        }
    }

    if (-not (Test-PortFree -TargetPort $Port)) {
        Write-Host "Port $Port je zauzet od strane drugog procesa; trazim slobodan port u opsegu 8080..8090..." -ForegroundColor Yellow
        $selectedPort = $null
        foreach ($candidate in 8080..8090) {
            if (Test-PortFree -TargetPort $candidate) {
                $selectedPort = $candidate
                break
            }
        }
        if ($null -eq $selectedPort) {
            throw "Nijedan slobodan port nije pronadjen u opsegu 8080..8090."
        }
        $Port = $selectedPort
    }

    # Step 3: Start background visualizer server
    $PythonExe = (Get-Command python -ErrorAction Stop).Source
    Write-Host "Pokrecem background visualizer server na portu $Port..." -ForegroundColor Yellow

    $proc = Start-Process -FilePath $PythonExe `
        -ArgumentList @('scripts/serve_visualizer.py', '--port', "$Port") `
        -WorkingDirectory $BaseDir `
        -WindowStyle Hidden `
        -RedirectStandardOutput $StdoutLog `
        -RedirectStandardError $StderrLog `
        -PassThru

    Set-Content -Path $PidFile -Value $proc.Id -Encoding Ascii

    # Step 4: Poll /health and / until both respond 200 with non-empty body
    $BaseUrl = "http://localhost:$Port"
    $HealthUrl = "$BaseUrl/health"
    $RootUrl = "$BaseUrl/"
    $ready = $false

    for ($i = 0; $i -lt 30; $i++) {
        if ($proc.HasExited) {
            break
        }
        try {
            $healthResp = Invoke-WebRequest -Uri $HealthUrl -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
            $rootResp = Invoke-WebRequest -Uri $RootUrl -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop

            $healthLen = Get-ResponseBodyLength -Response $healthResp
            $rootLen = Get-ResponseBodyLength -Response $rootResp

            if ($healthResp.StatusCode -eq 200 -and $healthLen -gt 0 -and
                $rootResp.StatusCode -eq 200 -and $rootLen -gt 0) {
                $ready = $true
                break
            }
        }
        catch {
            Start-Sleep -Milliseconds 200
            continue
        }
        Start-Sleep -Milliseconds 200
    }

    if (-not $ready) {
        Write-Host "Server nije odgovorio ispravno na $BaseUrl." -ForegroundColor Red
        if (Test-Path $StderrLog) {
            Write-Host "--- Poslednje linije logs\server_stderr.log ---" -ForegroundColor Red
            Get-Content -Path $StderrLog -Tail 30 -ErrorAction SilentlyContinue | ForEach-Object {
                Write-Host $_ -ForegroundColor Red
            }
        }
        throw "Pokretanje visualizer servera na portu $Port nije uspelo."
    }

    # Step 5: Report status and optionally open browser
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host " TVTR 2D Neon Mind-Map server je aktivan!" -ForegroundColor Green
    Write-Host " URL        : $BaseUrl" -ForegroundColor Cyan
    Write-Host " PID        : $($proc.Id)" -ForegroundColor Cyan
    Write-Host " PID fajl   : $PidFile" -ForegroundColor DarkGray
    Write-Host " Server log : $ServerLog" -ForegroundColor DarkGray
    Write-Host " Stdout log : $StdoutLog" -ForegroundColor DarkGray
    Write-Host " Stderr log : $StderrLog" -ForegroundColor DarkGray
    Write-Host "==============================================" -ForegroundColor Green

    if (-not $NoBrowser) {
        $TargetUrl = $BaseUrl
        if ($Galaxy -and $Galaxy -ne 'x-bookmarks') {
            $TargetUrl = "$BaseUrl/?galaxy=$Galaxy&theme=$Galaxy"
        }
        Start-Process $TargetUrl | Out-Null
    }
}
finally {
    Pop-Location
}
