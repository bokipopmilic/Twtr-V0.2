$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$BaseDir = Split-Path -Parent $PSScriptRoot
$DesktopDir = [Environment]::GetFolderPath('Desktop')
if ([string]::IsNullOrWhiteSpace($DesktopDir) -or -not (Test-Path -LiteralPath $DesktopDir)) {
    throw "Desktop direktorijum nije pronadjen."
}

$shortcuts = @(
    @{
        LinkName    = 'TVTR Tech.lnk'
        TargetBatch = 'tvtr tech.bat'
        IconRelPath = 'visualizer\icons\tvtr_tech.ico'
        Description = 'TVTR 2D Mind-Map - Tech & AI'
    },
    @{
        LinkName    = 'TVTR Srbija.lnk'
        TargetBatch = 'tvtr srbija.bat'
        IconRelPath = 'visualizer\icons\tvtr_srbija.ico'
        Description = 'TVTR 2D Mind-Map - Srbija'
    },
    @{
        LinkName    = 'TVTR Zavere.lnk'
        TargetBatch = 'tvtr zavere.bat'
        IconRelPath = 'visualizer\icons\tvtr_zavere.ico'
        Description = 'TVTR 2D Mind-Map - Zavere & Nauka'
    },
    @{
        LinkName    = 'TVTR Random.lnk'
        TargetBatch = 'tvtr random.bat'
        IconRelPath = 'visualizer\icons\tvtr_random.ico'
        Description = 'TVTR 2D Mind-Map - Random'
    }
)

$shell = New-Object -ComObject WScript.Shell
try {
    foreach ($item in $shortcuts) {
        $targetPath = Join-Path $BaseDir $item.TargetBatch
        $iconPath = Join-Path $BaseDir $item.IconRelPath
        $linkPath = Join-Path $DesktopDir $item.LinkName

        if (-not (Test-Path -LiteralPath $targetPath)) {
            throw "Nedostaje ciljni launcher: $targetPath"
        }
        if (-not (Test-Path -LiteralPath $iconPath)) {
            throw "Nedostaje ikonica: $iconPath"
        }

        $shortcut = $shell.CreateShortcut($linkPath)
        $shortcut.TargetPath = $targetPath
        $shortcut.WorkingDirectory = $BaseDir
        $shortcut.IconLocation = "$iconPath,0"
        $shortcut.Description = $item.Description
        $shortcut.WindowStyle = 7
        $shortcut.Save()

        Write-Host "Kreirana precica: $linkPath -> $($item.TargetBatch)" -ForegroundColor Green
    }
}
finally {
    if ($null -ne $shell) {
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($shell)
    }
}
