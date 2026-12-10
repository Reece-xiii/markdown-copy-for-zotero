# Markdown Copy for Zotero: the starter (tickets 19 and 20).
#
# The README's one line fetches this and runs it, typed in a PowerShell window:
#   irm <address of this file> | iex
# It asks where the project folder should go, downloads the project there as a
# zip (no git needed), and runs the install script, install.bat, which asks the
# rest. Where the folder already holds the project, it runs the install script
# without downloading again.
#
# It runs inside the window the line was typed in, Windows PowerShell 5.1 or
# PowerShell 7, and no second PowerShell is started: Microsoft Defender was
# seen to stop a PowerShell started with a line that fetches a script and runs
# it (ticket 20). So all of it is in one block, `& { ... }`: the names and the
# settings it uses are the block's own and are gone when it ends, and it stops
# by leaving the block (`return`), never by ending the session (`exit` would
# close the window).
#
# MDCOPY_ARCHIVE, when set, names another zip of the project to fetch: a test
# against a local copy uses it.

& {
    # The repository's address: the one place it stands in this file.
    $Repository = 'https://github.com/Reece-xiii/markdown-copy-for-zotero'
    $Branch = 'main'

    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'  # Windows PowerShell's own bar slows a download badly

    # Says why the starter stops. The caller then leaves the block: `return`.
    function Write-Why([string] $Why) {
        Write-Host ''
        Write-Host "  $Why"
    }

    try {
        $archive = if ($env:MDCOPY_ARCHIVE) { $env:MDCOPY_ARCHIVE } else { "$Repository/archive/refs/heads/$Branch.zip" }

        Write-Host ''
        Write-Host 'Markdown Copy for Zotero'
        Write-Host ''
        Write-Host '  This downloads the project into a folder of its own and installs it there.'
        Write-Host '  The folder grows to about 4 GB and cannot be moved afterwards.'
        Write-Host '  Ctrl+C stops it at any time.'
        Write-Host ''
        Write-Host '  Enter alone takes the answer in brackets.'
        Write-Host ''

        $default = Join-Path $env:USERPROFILE 'mdcopy'
        while ($true) {
            # The question as the install script puts one that asks for a value:
            # what Enter gives stands in brackets. `Read-Host` with words of its
            # own would add a colon, so the words are written first.
            Write-Host "  Project folder? [$default] " -NoNewline
            $typed = "$(Read-Host)".Trim().Trim('"')
            $folder = if ($typed) { [Environment]::ExpandEnvironmentVariables($typed) } else { $default }
            if ($folder -notmatch '^[A-Za-z]:\\') {
                Write-Host '  That is not a whole path.'
                Write-Host '    To give one: begin with the drive, as in D:\mdcopy'
                continue
            }
            if (Test-Path -LiteralPath $folder -PathType Leaf) {
                Write-Host '  That is a file, not a folder.'
                Write-Host '    To go on: type another folder'
                continue
            }
            break
        }

        $theProject = (Test-Path -LiteralPath (Join-Path $folder 'install.bat')) -and (Test-Path -LiteralPath (Join-Path $folder 'mdcopy'))
        if ($theProject) {
            Write-Host ''
            Write-Host "  Already there: $folder"
            Write-Host '  Nothing is downloaded.'
        } else {
            # The download is unpacked inside the chosen folder, so that its files
            # are moved on one drive: Windows PowerShell cannot move a folder from
            # one drive to another. A starter stopped part way leaves only this.
            $unpacking = Join-Path $folder '.mdcopy-unpacking'
            if (Test-Path -LiteralPath $unpacking) {
                Remove-Item -LiteralPath $unpacking -Recurse -Force
            }
            if ((Test-Path -LiteralPath $folder) -and (Get-ChildItem -LiteralPath $folder -Force | Select-Object -First 1)) {
                Write-Why "$folder already holds other files."
                Write-Host '    To go on: run the line again and choose a new or empty folder'
                return
            }

            $size = 'about 1 MB'
            try {
                $head = Invoke-WebRequest -Uri $archive -Method Head -UseBasicParsing
                $length = $head.Headers['Content-Length']
                if ($length) { $size = '{0:N1} MB' -f ([double]"$length" / 1MB) }
            } catch { }

            Write-Host ''
            # Where it comes from, as a name and no more: "github.com".
            $from = ([Uri]$archive).Host
            if (-not $from) { $from = $archive }
            Write-Host "  Downloading the project ($size) from $from."
            New-Item -ItemType Directory -Path $unpacking -Force | Out-Null
            try {
                $zip = Join-Path $unpacking 'project.zip'
                try {
                    Invoke-WebRequest -Uri $archive -OutFile $zip -UseBasicParsing
                } catch {
                    Write-Why "The project could not be downloaded ($($_.Exception.Message))."
                    Write-Host '    To go on: check the internet connection, then run the line again'
                    return
                }
                $unpacked = Join-Path $unpacking 'unpacked'
                Expand-Archive -LiteralPath $zip -DestinationPath $unpacked
                # The zip holds one folder, named after the repository and the branch.
                $inside = @(Get-ChildItem -LiteralPath $unpacked)
                $top = if ($inside.Count -eq 1 -and $inside[0].PSIsContainer) { $inside[0].FullName } else { $unpacked }
                if (-not (Test-Path -LiteralPath (Join-Path $top 'install.bat'))) {
                    Write-Why 'What was downloaded is not the project: it has no install script.'
                    return
                }
                Get-ChildItem -LiteralPath $top -Force | Move-Item -Destination $folder
            } finally {
                # Also when the starter is stopped here, by `return` or by Ctrl+C.
                Remove-Item -LiteralPath $unpacking -Recurse -Force -ErrorAction SilentlyContinue
            }
        }

        Write-Host '  Starting the install script.'
        # The install script waits for a key at its end, for a window opened by a
        # double click; this window stays open, so it is told not to wait. The
        # word is taken back afterwards, however the script ends.
        $waitBefore = $env:MDCOPY_NO_PAUSE
        $env:MDCOPY_NO_PAUSE = '1'
        try {
            & (Join-Path $folder 'install.bat')
        } finally {
            $env:MDCOPY_NO_PAUSE = $waitBefore
        }
    } catch {
        # Something the starter did not foresee: a folder that cannot be written,
        # a zip that cannot be unpacked.
        Write-Why "The starter stopped: $($_.Exception.Message)"
        Write-Host '    To go on: run the line again'
        Write-Host '    To install by hand: download the project as a ZIP, unpack it, run install.bat'
    }
}
