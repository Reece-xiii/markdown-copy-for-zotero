# Markdown Copy for Zotero: the starter (tickets 19, 20 and 29).
#
# The README's one line fetches this and runs it, typed in a PowerShell window:
#   irm <address of this file> | iex
# It asks where the project folder should go, downloads the project there as a
# zip (no git needed), and runs the install script, install.bat, which asks the
# rest.
#
# Run again on a folder that holds an installed copy, it brings that copy up to
# the newest version on GitHub, if there is a newer one (ticket 29, box G): it
# asks first, then puts the new version's files in place of the old ones and
# leaves Python, the private environment, the launcher and the path as they
# are. The packages are installed again only when the new version pins other
# ones. A folder that holds the project but no finished install (one stopped
# part way) goes on to the install script, as before.
#
# It runs inside the window the line was typed in, Windows PowerShell 5.1 or
# PowerShell 7, and no second PowerShell is started: Microsoft Defender was
# seen to stop a PowerShell started with a line that fetches a script and runs
# it (ticket 20). So all of it is in one block, `& { ... }`: the names and the
# settings it uses are the block's own and are gone when it ends, and it stops
# by leaving the block (`return`), never by ending the session (`exit` would
# close the window).
#
# MDCOPY_ARCHIVE, when set, names another zip of the project to fetch, and
# MDCOPY_VERSION_FILE another copy of the newest `mdcopy/__init__.py`: a test
# against a local copy uses them.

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

    # The version a copy of `mdcopy/__init__.py` names, as "1.0" or "1.0.1"
    # (0.1.0 had three numbers); $null if none.
    function Get-VersionIn([string] $Text) {
        if ($Text -match '(?m)^__version__ = "(\d+\.\d+(\.\d+)?)"') { return $Matches[1] }
        return $null
    }

    # Whether a folder stands on the user's own path, as the install script puts it there.
    function Test-OnThePath([string] $Folder) {
        $path = [Environment]::GetEnvironmentVariable('Path', 'User')
        foreach ($entry in "$path".Split(';')) {
            $entry = [Environment]::ExpandEnvironmentVariables($entry.Trim()).TrimEnd('\')
            if ($entry -and ($entry -eq $Folder.TrimEnd('\'))) { return $true }
        }
        return $false
    }

    # The folder of an installed copy whose `mdcopy` is on the user's path; $null if none is.
    function Find-InstalledCopy {
        $path = [Environment]::GetEnvironmentVariable('Path', 'User')
        foreach ($entry in "$path".Split(';')) {
            $entry = [Environment]::ExpandEnvironmentVariables($entry.Trim()).TrimEnd('\')
            if (-not $entry -or (Split-Path -Leaf $entry) -ne 'command') { continue }
            if (-not (Test-Path -LiteralPath (Join-Path $entry 'mdcopy.cmd'))) { continue }
            $project = Split-Path -Parent $entry
            if ((Test-Path -LiteralPath (Join-Path $project 'install.bat')) -and
                (Test-Path -LiteralPath (Join-Path $project 'mdcopy\__init__.py'))) {
                return $project
            }
        }
        return $null
    }

    # A question answered yes or no, as the install script puts one (SQ-46):
    # Enter alone is yes, and an answer that is neither is asked again.
    function Read-YesOrNo([string] $Question) {
        while ($true) {
            Write-Host "  $Question [Y/n] " -NoNewline
            $typed = "$(Read-Host)".Trim().ToLowerInvariant()
            if ($typed -in @('', 'y', 'yes')) { return $true }
            if ($typed -in @('n', 'no')) { return $false }
            Write-Host '  Answer y or n.'
        }
    }

    # Downloads the project and unpacks it into $Unpacking. Gives back the
    # folder that holds the project's files, or $null when it could not, after
    # saying why. The caller removes $Unpacking, however it ends.
    function Get-Project([string] $Archive, [string] $Unpacking, [bool] $Updating) {
        $size = $null
        try {
            $head = Invoke-WebRequest -Uri $Archive -Method Head -UseBasicParsing
            $length = $head.Headers['Content-Length']
            if ($length) { $size = '{0:N1} MB' -f ([double]"$length" / 1MB) }
        } catch { }

        # Where it comes from, as a name and no more: "github.com". GitHub
        # gives no size for it: then none is said (ticket 29, A3).
        $from = ([Uri]$Archive).Host
        if (-not $from) { $from = $Archive }
        if ($size) {
            Write-Host "  Downloading the project ($size) from $from."
        } else {
            Write-Host "  Downloading the project from $from."
        }
        New-Item -ItemType Directory -Path $Unpacking -Force | Out-Null
        $zip = Join-Path $Unpacking 'project.zip'
        try {
            Invoke-WebRequest -Uri $Archive -OutFile $zip -UseBasicParsing
        } catch {
            Write-Why "The project could not be downloaded ($($_.Exception.Message))."
            if ($Updating) { Write-Host '  Nothing was changed.' }
            Write-Host '    To go on: check the internet connection, then run the line again'
            return $null
        }
        $unpacked = Join-Path $Unpacking 'unpacked'
        Expand-Archive -LiteralPath $zip -DestinationPath $unpacked
        # The zip holds one folder, named after the repository and the branch.
        $inside = @(Get-ChildItem -LiteralPath $unpacked)
        $top = if ($inside.Count -eq 1 -and $inside[0].PSIsContainer) { $inside[0].FullName } else { $unpacked }
        if (-not (Test-Path -LiteralPath (Join-Path $top 'install.bat'))) {
            Write-Why 'What was downloaded is not the project: it has no install script.'
            if ($Updating) { Write-Host '  Nothing was changed.' }
            return $null
        }
        return $top
    }

    # What a version of the project pins, as one text: its requirements files.
    function Get-Pinned([string] $Folder) {
        $requirements = Join-Path $Folder 'requirements'
        if (-not (Test-Path -LiteralPath $requirements)) { return '' }
        $texts = Get-ChildItem -LiteralPath $requirements -Filter '*.txt' | Sort-Object Name |
            ForEach-Object { $_.Name + "`n" + [IO.File]::ReadAllText($_.FullName).Replace("`r`n", "`n") }
        return ($texts -join "`n")
    }

    # Puts back every file of the old version that was moved aside, merging
    # with what is still in its place (a folder may have been moved in part).
    function Restore-Old([string] $Old, [string] $Folder) {
        foreach ($file in @(Get-ChildItem -LiteralPath $Old -Recurse -Force -File)) {
            $to = Join-Path $Folder $file.FullName.Substring($Old.Length + 1)
            try {
                New-Item -ItemType Directory -Path (Split-Path -Parent $to) -Force | Out-Null
                if (-not (Test-Path -LiteralPath $to)) { Move-Item -LiteralPath $file.FullName -Destination $to }
            } catch { }
        }
        if (-not @(Get-ChildItem -LiteralPath $Old -Recurse -Force -File)) {
            Remove-Item -LiteralPath $Old -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    try {
        $archive = if ($env:MDCOPY_ARCHIVE) { $env:MDCOPY_ARCHIVE } else { "$Repository/archive/refs/heads/$Branch.zip" }
        $versionFile = if ($env:MDCOPY_VERSION_FILE) { $env:MDCOPY_VERSION_FILE } else {
            "https://raw.githubusercontent.com/Reece-xiii/markdown-copy-for-zotero/$Branch/mdcopy/__init__.py"
        }

        Write-Host ''
        Write-Host 'Markdown Copy for Zotero'
        Write-Host ''
        Write-Host '  This installs mdcopy, or updates it if it is already installed.'
        Write-Host '  A new install takes about 4 GB, in a folder that cannot be moved afterwards.'
        Write-Host '  Ctrl+C stops it at any time.'
        Write-Host ''
        Write-Host '  Press Enter to accept the default, shown in brackets or as a capital letter.'
        Write-Host ''

        # An installed copy whose `mdcopy` is on the path is offered, so that
        # Enter alone brings it up to date (ticket 29, box G).
        $default = Find-InstalledCopy
        if (-not $default) { $default = Join-Path $env:USERPROFILE 'mdcopy' }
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
            $theProject = (Test-Path -LiteralPath (Join-Path $folder 'install.bat')) -and (Test-Path -LiteralPath (Join-Path $folder 'mdcopy'))
            if (-not $theProject) {
                # A starter stopped part way leaves only this behind.
                $leftOver = Join-Path $folder '.mdcopy-unpacking'
                if (Test-Path -LiteralPath $leftOver) {
                    Remove-Item -LiteralPath $leftOver -Recurse -Force
                }
                # Asked again, as for a file or a path without a drive (ticket 29, A2).
                if ((Test-Path -LiteralPath $folder) -and (Get-ChildItem -LiteralPath $folder -Force | Select-Object -First 1)) {
                    Write-Host "  $folder already holds other files."
                    Write-Host '    To go on: type a new or empty folder'
                    continue
                }
            }
            break
        }

        # The download is unpacked inside the chosen folder, so that its files
        # are moved on one drive: Windows PowerShell cannot move a folder from
        # one drive to another.
        $unpacking = Join-Path $folder '.mdcopy-unpacking'
        $installed = $theProject -and (Test-Path -LiteralPath (Join-Path $folder 'command\mdcopy.cmd'))

        if ($installed) {
            # An installed copy: brought up to the newest version, if there is one.
            $have = Get-VersionIn ([IO.File]::ReadAllText((Join-Path $folder 'mdcopy\__init__.py')))
            try {
                $answer = Invoke-WebRequest -Uri $versionFile -UseBasicParsing
                $content = $answer.Content
                if ($content -is [byte[]]) { $content = [Text.Encoding]::UTF8.GetString($content) }
                $newest = Get-VersionIn "$content"
                if (-not $newest) { throw 'no version was named there' }
            } catch {
                $reason = if ($_.Exception.Message) { $_.Exception.Message } else { "$_" }
                Write-Why "The newest version could not be found out ($reason)."
                Write-Host '    To go on: check the internet connection, then run the line again'
                return
            }

            Write-Host ''
            if ($have -and ([version]$have -ge [version]$newest)) {
                Write-Host "  Installed here: mdcopy $have, the newest."
                Write-Host '  Nothing was changed.'
                return
            }
            $haveInWords = if ($have) { $have } else { '(version not known)' }
            Write-Host "  Installed here: mdcopy $haveInWords"
            Write-Host "  On GitHub:      mdcopy $newest"
            if (-not (Read-YesOrNo "Update to ${newest}?")) {
                Write-Host '  Nothing was changed.'
                return
            }

            Write-Host ''
            # What the install made stays: Python, the private environment and
            # the launcher. Everything else in the folder is the project's own
            # files, and gives way to the new version's. Nothing is deleted
            # until the new files are all in place: the old ones are moved
            # aside first, and put back if anything goes wrong.
            $kept = @('python', 'environment', 'command', '.mdcopy-unpacking', '.mdcopy-old')
            $old = Join-Path $folder '.mdcopy-old'
            $swapped = $false
            try {
                $top = Get-Project $archive $unpacking $true
                if (-not $top) { return }
                if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Recurse -Force }
                New-Item -ItemType Directory -Path $old -Force | Out-Null
                $newMoved = New-Object System.Collections.Generic.List[string]
                try {
                    foreach ($item in @(Get-ChildItem -LiteralPath $folder -Force | Where-Object { $kept -notcontains $_.Name })) {
                        Move-Item -LiteralPath $item.FullName -Destination $old
                    }
                    foreach ($item in @(Get-ChildItem -LiteralPath $top -Force)) {
                        # Counted before it is moved: one moved in part is taken out too.
                        $newMoved.Add($item.Name)
                        Move-Item -LiteralPath $item.FullName -Destination $folder
                    }
                    $swapped = $true
                } catch {
                    Write-Why "The new files could not be put in place ($($_.Exception.Message))."
                    Write-Host '  Nothing was changed.'
                    Write-Host '    To go on: close anything that uses the folder, then run the line again'
                    return
                } finally {
                    if (-not $swapped) {
                        # Stopped or failed part way: the new files go, the old ones come back.
                        foreach ($name in $newMoved) {
                            Remove-Item -LiteralPath (Join-Path $folder $name) -Recurse -Force -ErrorAction SilentlyContinue
                        }
                        Restore-Old $old $folder
                    }
                }
                $samePackages = (Get-Pinned $old) -eq (Get-Pinned $folder)
            } finally {
                # Also when the starter is stopped here, by `return` or by Ctrl+C.
                Remove-Item -LiteralPath $unpacking -Recurse -Force -ErrorAction SilentlyContinue
                if ($swapped) { Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue }
            }

            if ($samePackages) {
                Write-Host "  Updated to mdcopy $newest."
                $command = Join-Path $folder 'command'
                if (Test-OnThePath $command) {
                    Write-Host '    To check it: mdcopy doctor'
                } else {
                    # As the install's closing words put it (ticket 29, A1).
                    Write-Host "    To check it: cd `"$command`""
                    Write-Host '                 .\mdcopy doctor'
                }
                return
            }
            Write-Host "  mdcopy $newest needs other packages."
        } elseif ($theProject) {
            # The project without a finished install: the install script goes on.
            Write-Host ''
            Write-Host "  Already there: $folder"
            Write-Host '  Nothing is downloaded.'
        } else {
            Write-Host ''
            try {
                $top = Get-Project $archive $unpacking $false
                if (-not $top) { return }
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
