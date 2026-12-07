# Builds installer\Output\CDS_2026_Setup_v<version>.exe (+ setup-N.bin data files).
#
# Every run makes a new version: write what changed in installer\release_notes.txt
# (one change per line), then run this script. It bumps the version (1.0.0 -> 1.0.1),
# adds the notes to whats_new.json (shown in the launcher's "What's New" window and on the
# installer's first page) and empties release_notes.txt.
#   -Minor      bump 1.0.x -> 1.1.0 instead
#   -NoBump     rebuild the current version (no new entry)
#   -Publish    also make CDS_2026_Update.zip (launcher + tools, no game files) and publish it as a
#               GitHub release; installed launchers find it with their "Updates" button
#   -NoInstaller skip the full setup (use with -Publish for a quick launcher-only update)
#   -PublishInstaller  upload the full setup (exe + bin pieces) as a release of the private repo
#               named in installer\private_repo.txt (not in git) or $env:CDS_PRIVATE_REPO
#
# Only the newest version is kept: after a publish the older releases (and their tags) are
# deleted, and so are older setups in installer\Output. Every published file must be under
# $maxFile bytes so it can also be posted on Telegram (2 GB limit); the setup is split into
# 1.9 GB pieces by DiskSliceSize in cds_setup.iss.
param([switch]$Minor, [switch]$NoBump, [switch]$Publish, [switch]$NoInstaller, [switch]$PublishInstaller)
$repo = 'jaafer12/CDS-2026-Remaster'
$maxFile = 2000000000
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$inst = Join-Path $root 'installer'
$wnPath = Join-Path $root 'whats_new.json'
$notesPath = Join-Path $inst 'release_notes.txt'
$utf8 = New-Object Text.UTF8Encoding $false

function Assert-TelegramSize($files) {
    foreach ($f in $files) {
        $len = (Get-Item $f).Length
        if ($len -ge $maxFile) { throw "$f is $([math]::Round($len / 1GB, 2)) GB: too big for Telegram (2 GB)" }
    }
}

# Delete every release of $r except v$keep, with its git tag.
function Remove-OldReleases($r, $keep) {
    $tags = & gh release list --repo $r --limit 100 --json tagName -q '.[].tagName'
    foreach ($t in $tags) {
        if ($t -and $t -ne "v$keep") {
            & gh release delete $t --repo $r --yes --cleanup-tag
            if ($LASTEXITCODE) { throw "could not delete release $t of $r" }
            Write-Host "Deleted old release $t ($r)"
        }
    }
}

# --- version + notes ---
$entries = @()
if (Test-Path $wnPath) { $entries = [IO.File]::ReadAllText($wnPath, $utf8) | ConvertFrom-Json; $entries = @($entries) }
if (-not $NoBump -or -not $entries) {
    $notes = @()
    if (Test-Path $notesPath) { $notes = @([IO.File]::ReadAllLines($notesPath, $utf8) | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith('#') }) }
    if (-not $notes) { $notes = @('تحسينات وإصلاحات.') }
    if ($entries) {
        $v = [version]$entries[0].version
        $new = if ($Minor) { "$($v.Major).$($v.Minor + 1).0" } else { "$($v.Major).$($v.Minor).$($v.Build + 1)" }
    } else { $new = '1.0.0' }
    $entry = [pscustomobject]@{ version = $new; date = (Get-Date -Format 'yyyy-MM-dd'); notes = [object[]]$notes }
    $entries = @($entry) + $entries
    [IO.File]::WriteAllText($wnPath, (ConvertTo-Json -InputObject $entries -Depth 5), $utf8)
    [IO.File]::WriteAllText($notesPath, "# اكتب كل تغيير في سطر، ثم شغّل build_installer.ps1`r`n", $utf8)
}
$version = $entries[0].version
Write-Host "Version $version"

# Installer first page: the last few releases as plain text (UTF-8 with BOM for Inno Setup).
$txt = foreach ($e in ($entries | Select-Object -First 4)) {
    "الإصدار $($e.version)   ($($e.date))"
    foreach ($n in $e.notes) { "  • $n" }
    ''
}
[IO.File]::WriteAllText((Join-Path $inst 'whats_new.txt'), ("ما الجديد`r`n`r`n" + ($txt -join "`r`n")), (New-Object Text.UTF8Encoding $true))

# --- part 2 videos: ship the HD set live (Data\FMV) and the originals in FMV_Original ---
$data = Join-Path $root 'Conflict.Desert.Storm.the two part.(1+2).pc\Conflict Desert Storm II Back to Baghdad\Data'
$hdStore = Join-Path $data 'FMV_HD'; $origStore = Join-Path $data 'FMV_Original'
if (Test-Path $hdStore) {
    New-Item -ItemType Directory -Force $origStore | Out-Null
    foreach ($f in Get-ChildItem $hdStore -Filter *.bik) {
        $live = Join-Path $data "FMV\$($f.Name)"; $parked = Join-Path $origStore $f.Name
        if ((Test-Path $live) -and -not (Test-Path $parked)) { Move-Item $live $parked }
        if (-not (Test-Path $live)) { Move-Item $f.FullName $live }
    }
}

# --- launcher exe (PyInstaller, one folder) ---
$build = Join-Path $inst 'build'
& python -m PyInstaller --noconfirm --clean --windowed --name CDS_Launcher `
    --icon (Join-Path $root 'launcher_assets\cds_2026.ico') `
    --distpath (Join-Path $build 'dist') --workpath (Join-Path $build 'work') --specpath $build `
    --hidden-import runpy --hidden-import webview `
    --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module gevent --exclude-module tkinter `
    (Join-Path $root 'CDS_2026_Launcher.pyw')
if ($LASTEXITCODE) { throw "PyInstaller failed ($LASTEXITCODE)" }

# --- installer ---
if (-not $NoInstaller) {
    $iscc = 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
    & $iscc "/DAppVersion=$version" (Join-Path $inst 'cds_setup.iss')
    if ($LASTEXITCODE) { throw "Inno Setup failed ($LASTEXITCODE)" }
    Write-Host "Done: $(Join-Path $inst "Output\CDS_2026_Setup_v$version.exe")"
}

# --- keep only this version's files in installer\Output ---
$out = Join-Path $inst 'Output'
if ((Test-Path $out) -and (Test-Path (Join-Path $out "CDS_2026_Setup_v$version.exe"))) {
    Get-ChildItem $out -Filter 'CDS_2026_Setup_v*' | Where-Object { $_.Name -notlike "CDS_2026_Setup_v$version[.-]*" } |
        ForEach-Object { Remove-Item $_.FullName -Force; Write-Host "Removed old $($_.Name)" }
}
if (Test-Path $out) {
    Get-ChildItem $out -Directory -Filter 'update_v*' | Where-Object { $_.Name -ne "update_v$version" } |
        ForEach-Object { Remove-Item $_.FullName -Recurse -Force }
}

# --- update package + GitHub release ---
if ($Publish) {
    # Same files as the installer's [Files] section, minus the games and the player's own data.
    $stage = Join-Path $build 'update'
    if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
    New-Item -ItemType Directory $stage | Out-Null
    Copy-Item (Join-Path $build 'dist\CDS_Launcher\*') $stage -Recurse
    foreach ($f in 'whats_new.json', 'CDS_2026_Launcher.pyw', 'CDS_Live_Subtitles.pyw') { Copy-Item (Join-Path $root $f) $stage }
    $skip = '\\(save_backups|screenshots|music|safe_mode_backup_[^\\]*|__pycache__)(\\|$)|\\(launcher_config\.json|cds2_stream_start\.pyw|[^\\]*\.done)$'
    foreach ($d in 'launcher_assets', 'remake_3d') {
        $src = Join-Path $root $d
        if (-not (Test-Path $src)) { continue }
        Get-ChildItem $src -Recurse -File | Where-Object { $_.FullName.Substring($src.Length) -notmatch $skip } | ForEach-Object {
            $dst = Join-Path $stage ($d + $_.FullName.Substring($src.Length))
            New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
            Copy-Item $_.FullName $dst
        }
    }
    $relDir = Join-Path $inst "Output\update_v$version"
    New-Item -ItemType Directory -Force $relDir | Out-Null
    $zip = Join-Path $relDir 'CDS_2026_Update.zip'
    if (Test-Path $zip) { Remove-Item $zip }
    Compress-Archive -Path (Join-Path $stage '*') -DestinationPath $zip -CompressionLevel Optimal
    $notesFile = Join-Path $relDir 'notes.md'
    [IO.File]::WriteAllText($notesFile, (($entries[0].notes | ForEach-Object { "- $_" }) -join "`n"), $utf8)
    Assert-TelegramSize @($zip)
    & gh release create "v$version" $zip --repo $repo --title "الإصدار $version" --notes-file $notesFile
    if ($LASTEXITCODE) { throw "gh release failed ($LASTEXITCODE)" }
    Write-Host "Published v$version to https://github.com/$repo/releases"
    Remove-OldReleases $repo $version
}

# --- full setup to the private repo ---
if ($PublishInstaller) {
    $priv = $env:CDS_PRIVATE_REPO
    $privFile = Join-Path $inst 'private_repo.txt'
    if (-not $priv -and (Test-Path $privFile)) { $priv = ([IO.File]::ReadAllText($privFile)).Trim() }
    if (-not $priv) { throw "put the private repo (owner/name) in $privFile" }
    $files = @(Get-ChildItem $out -Filter "CDS_2026_Setup_v$version*" | Where-Object { $_.Extension -in '.exe', '.bin' } | ForEach-Object FullName)
    if (-not ($files -like '*.exe')) { throw "no setup for v$version in $out (build it without -NoInstaller first)" }
    Assert-TelegramSize $files
    & gh release create "v$version" @files --repo $priv --title "Full installer v$version" --notes "Run the .exe with the .bin files in the same folder."
    if ($LASTEXITCODE) { throw "gh release (installer) failed ($LASTEXITCODE)" }
    Write-Host "Uploaded the setup for v$version to the private repo"
    Remove-OldReleases $priv $version
}
