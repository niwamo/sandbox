# Sandbox: a thin, manifest-driven wrapper around docker for launching dev containers.
#
# This mirrors the Python implementation in src/sb. The per-image manifest schema
# and the launch pipeline (resolve images root -> load manifest -> staleness check ->
# build if needed -> assemble docker args -> run) are the shared contract documented
# in README.md.

$script:AllEnvDenylist = @('PATH', 'HOME', 'HOSTNAME')
$script:DockerUser = 'niwamo'
$script:FallbackBasename = 'workspace'

function Resolve-SandboxImagesRoot {
    if ($env:Sandbox_IMAGES_DIR) {
        return $env:Sandbox_IMAGES_DIR
    }
    return (Resolve-Path (Join-Path $PSScriptRoot '../../images')).Path
}

function Get-SandboxImages {
    param([string]$ImagesRoot)
    # Every image needs a Dockerfile; a manifest.json is optional, so the Dockerfile
    # is what marks a directory as an image.
    if (-not (Test-Path $ImagesRoot)) { return @() }
    Get-ChildItem -Directory $ImagesRoot |
        Where-Object { Test-Path (Join-Path $_.FullName 'Dockerfile') } |
        ForEach-Object { $_.Name } |
        Sort-Object
}

function Get-SandboxManifest {
    param([string]$ImagesRoot, [string]$Name)

    $imageDir = Join-Path $ImagesRoot $Name
    if (-not (Test-Path (Join-Path $imageDir 'Dockerfile'))) { return $null }

    # The manifest.json is optional: when it is absent, apply all defaults.
    $manifestPath = Join-Path $imageDir 'manifest.json'
    if (Test-Path $manifestPath) {
        $data = Get-Content -Raw $manifestPath | ConvertFrom-Json
    }
    else {
        $data = [pscustomobject]@{}
    }

    $manifestName = if ($data.name) { $data.name } else { $Name }
    $context = if ($data.context) { $data.context } else { '.' }
    $contextDir = (Resolve-Path (Join-Path $imageDir $context)).Path
    $tag = if ($data.tag) { $data.tag } else { "$script:DockerUser/$manifestName`:latest" }

    $mounts = @()
    foreach ($m in @($data.mounts)) {
        if ($null -eq $m) { continue }
        $mounts += @{
            src      = $m.src
            dst      = $m.dst
            ro       = [bool]$m.ro
            required = [bool]$m.required
        }
    }

    $envPassthrough = @()
    foreach ($e in @($data.env_passthrough)) {
        if ($null -ne $e) { $envPassthrough += $e }
    }

    $command = $null
    if ($data.PSObject.Properties.Name -contains 'command' -and $null -ne $data.command) {
        $command = @($data.command)
    }

    return @{
        Name           = $manifestName
        ContextDir     = $contextDir
        Dockerfile     = if ($data.dockerfile) { $data.dockerfile } else { 'Dockerfile' }
        Tag            = $tag
        User           = $data.user
        Mounts         = $mounts
        EnvPassthrough = $envPassthrough
        WorkdirMount   = (Get-SandboxWorkdirMount $data)
        Command        = $command
        Interactive    = if ($data.PSObject.Properties.Name -contains 'interactive') { [bool]$data.interactive } else { $true }
    }
}

function Get-SandboxWorkdirMount {
    param($data)
    # A missing key uses defaults; an explicit null disables the working-dir mount.
    if ($data.PSObject.Properties.Name -notcontains 'workdir_mount') {
        return @{ Enabled = $true; ContainerPath = '/opt/{basename}'; SetWorkdir = $true }
    }
    $value = $data.workdir_mount
    if ($null -eq $value) { return $null }
    return @{
        Enabled       = if ($value.PSObject.Properties.Name -contains 'enabled') { [bool]$value.enabled } else { $true }
        ContainerPath = if ($value.container_path) { $value.container_path } else { '/opt/{basename}' }
        SetWorkdir    = if ($value.PSObject.Properties.Name -contains 'set_workdir') { [bool]$value.set_workdir } else { $true }
    }
}

function Get-SandboxSafeBasename {
    param([string]$Cwd)
    $base = Split-Path -Leaf $Cwd
    if (-not $base -or $base -eq '.' -or $base -eq '..') { return $script:FallbackBasename }
    if ($base -match '^[A-Za-z0-9._-]+$') { return $base }
    return $script:FallbackBasename
}

function Expand-SandboxPath {
    param([string]$Value, [string]$Cwd, [hashtable]$EnvTable)
    $out = $Value.Replace('{cwd}', $Cwd).Replace('{basename}', (Get-SandboxSafeBasename $Cwd))
    if ($out.StartsWith('~')) {
        $homeDir = $EnvTable['HOME']
        if (-not $homeDir) { $homeDir = $EnvTable['USERPROFILE'] }
        if (-not $homeDir) { $homeDir = '' }
        $out = $homeDir + $out.Substring(1)
    }
    return [regex]::Replace($out, '\$\{([^}]+)\}', {
            param($match)
            $v = $EnvTable[$match.Groups[1].Value]
            if ($null -eq $v) { '' } else { $v }
        })
}

function ConvertTo-SandboxHostPath {
    param([string]$Path, [bool]$Windows)
    if (-not $Windows) { return $Path }
    $p = $Path.Replace('\', '/')
    if ($p.Length -ge 2 -and $p[1] -eq ':' -and [char]::IsLetter($p[0])) {
        $p = '/' + ([string]$p[0]).ToLower() + $p.Substring(2)
    }
    return $p
}

function ConvertFrom-SandboxMountSpec {
    param([string]$Spec)
    $ro = $false
    $body = $Spec
    foreach ($suffix in @(':ro', ':rw')) {
        if ($body.EndsWith($suffix)) {
            $ro = $suffix -eq ':ro'
            $body = $body.Substring(0, $body.Length - $suffix.Length)
            break
        }
    }
    $sep = $body.LastIndexOf(':')
    if ($sep -le 0) { throw "invalid mount spec (need SRC:DST): $Spec" }
    return @{ src = $body.Substring(0, $sep); dst = $body.Substring($sep + 1); ro = $ro }
}

function Get-SandboxEnv {
    # Decide which env vars to forward, and which values must be injected. Returns
    # @{ Names = <ordered list>; Overrides = <ordered KEY->VALUE> }.
    #
    # Names are forwarded as `-e KEY` (name only). Overrides holds just the explicit
    # `-e KEY=VALUE` literals whose value must be injected into docker's environment;
    # passthrough / -AllEnv vars already exist in the environment docker inherits, so
    # they carry no value here. This keeps secret values out of the process listing.
    param($Manifest, $Opts, [hashtable]$EnvTable)
    $names = [ordered]@{}   # insertion-ordered set of names to forward
    $overrides = [ordered]@{}

    foreach ($key in $Manifest.EnvPassthrough) {
        if ($EnvTable.Contains($key)) { $names[$key] = $null }
    }
    if ($Opts.AllEnv) {
        foreach ($key in $EnvTable.Keys) {
            if ($script:AllEnvDenylist -notcontains $key) { $names[$key] = $null }
        }
    }
    foreach ($item in $Opts.Env) {
        $eq = $item.IndexOf('=')
        if ($eq -ge 0) {
            $key = $item.Substring(0, $eq)
            $names[$key] = $null
            $overrides[$key] = $item.Substring($eq + 1)
        }
        elseif ($EnvTable.Contains($item)) {
            $names[$item] = $null
        }
    }

    return @{ Names = @($names.Keys); Overrides = $overrides }
}

function Resolve-SandboxMount {
    param($Mount, [string]$Cwd, [hashtable]$EnvTable, [bool]$Windows)
    $src = Expand-SandboxPath $Mount.src $Cwd $EnvTable
    if (-not (Test-Path $src)) {
        if ($Mount.required) { throw "mount source does not exist: $src" }
        return $null
    }
    $hostPath = ConvertTo-SandboxHostPath $src $Windows
    $spec = "$hostPath`:$($Mount.dst)"
    if ($Mount.ro) { $spec += ':ro' }
    return $spec
}

function Build-SandboxRunArgs {
    param($Manifest, $Opts, [string]$Cwd, [hashtable]$EnvTable, [bool]$IsTty, [bool]$Windows)

    $dockerArgs = @('run', '--rm')

    if ($Manifest.Interactive -and $IsTty) { $dockerArgs += '-it' }
    if ($Opts.Name) { $dockerArgs += @('--name', $Opts.Name) }

    $user = if ($null -ne $Opts.User) { $Opts.User } else { $Manifest.User }
    if ($user) { $dockerArgs += @('-u', $user) }

    $workdir = $null
    if ($Manifest.WorkdirMount -and $Manifest.WorkdirMount.Enabled) {
        $containerPath = Expand-SandboxPath $Manifest.WorkdirMount.ContainerPath $Cwd $EnvTable
        $hostPath = ConvertTo-SandboxHostPath $Cwd $Windows
        $dockerArgs += @('-v', "$hostPath`:$containerPath")
        if ($Manifest.WorkdirMount.SetWorkdir) { $workdir = $containerPath }
    }

    foreach ($mount in $Manifest.Mounts) {
        $spec = Resolve-SandboxMount $mount $Cwd $EnvTable $Windows
        if ($null -ne $spec) { $dockerArgs += @('-v', $spec) }
    }

    foreach ($raw in $Opts.Mounts) {
        $parsed = ConvertFrom-SandboxMountSpec $raw
        $parsed.required = $true
        $spec = Resolve-SandboxMount $parsed $Cwd $EnvTable $Windows
        $dockerArgs += @('-v', $spec)
    }

    $forward = Get-SandboxEnv $Manifest $Opts $EnvTable
    foreach ($key in $forward.Names) {
        $dockerArgs += @('-e', $key)
    }

    if ($workdir) { $dockerArgs += @('-w', $workdir) }
    $dockerArgs += $Manifest.Tag

    $command = if ($Opts.Command) { $Opts.Command } else { $Manifest.Command }
    if ($command) { $dockerArgs += $command }

    return @{ Args = $dockerArgs; Env = $forward.Overrides }
}

function ConvertFrom-SandboxDockerTime {
    param([string]$Value)
    # Trim docker's nanosecond precision to the 7 fractional digits .NET accepts.
    $text = [regex]::Replace($Value.Trim(), '(\.\d{7})\d+', '$1')
    return [datetimeoffset]::Parse(
        $text, [cultureinfo]::InvariantCulture,
        [System.Globalization.DateTimeStyles]::RoundtripKind).UtcDateTime
}

function Get-SandboxImageCreated {
    param([string]$Tag)
    $created = & docker inspect -f '{{.Created}}' $Tag 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    return ConvertFrom-SandboxDockerTime $created
}

function Get-SandboxNewestMtime {
    param([string]$Dir)
    $newest = (Get-Item $Dir).LastWriteTimeUtc
    foreach ($item in (Get-ChildItem -Recurse -Force $Dir)) {
        if ($item.LastWriteTimeUtc -gt $newest) { $newest = $item.LastWriteTimeUtc }
    }
    return $newest
}

function Get-SandboxEnvTable {
    $table = @{}
    Get-ChildItem Env: | ForEach-Object { $table[$_.Name] = $_.Value }
    return $table
}

function Invoke-Sandbox {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory, Position = 0)][string]$Image,
        [Alias('r')][switch]$Rebuild,
        [switch]$NoBuild,
        [Alias('e')][string[]]$Env = @(),
        [switch]$AllEnv,
        [Alias('v')][string[]]$Mount = @(),
        [Alias('u')][string]$User,
        [string]$Name,
        [switch]$DryRun,
        [Parameter(ValueFromRemainingArguments)][string[]]$Command = @()
    )

    if ($Command.Count -gt 0 -and $Command[0] -eq '--') {
        $Command = $Command[1..($Command.Count - 1)]
    }

    $imagesRoot = Resolve-SandboxImagesRoot
    $manifest = Get-SandboxManifest $imagesRoot $Image
    if ($null -eq $manifest) {
        $available = (Get-SandboxImages $imagesRoot) -join ', '
        Write-Error "unknown image '$Image'; available images: $available"
        return
    }

    $opts = @{
        Rebuild = [bool]$Rebuild
        NoBuild = [bool]$NoBuild
        Env     = $Env
        AllEnv  = [bool]$AllEnv
        Mounts  = $Mount
        User    = if ($PSBoundParameters.ContainsKey('User')) { $User } else { $null }
        Name    = $Name
        Command = $Command
    }

    $cwd = (Get-Location).Path
    $envTable = Get-SandboxEnvTable
    $windows = if ($null -eq $IsWindows) { $true } else { $IsWindows }
    $isTty = -not [Console]::IsInputRedirected

    try {
        $built = Build-SandboxRunArgs $manifest $opts $cwd $envTable $isTty $windows
    }
    catch {
        Write-Error "sb: $($_.Exception.Message)"
        return
    }
    $runArgs = $built.Args
    $runEnv = $built.Env

    if ($DryRun) {
        # Only env var names appear here (the values are passed through the
        # environment), so this never prints secrets.
        Write-Output ('docker ' + ($runArgs -join ' '))
        return
    }

    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Write-Error 'sb: docker is not installed or not on PATH'
        return
    }

    $created = Get-SandboxImageCreated $manifest.Tag
    $missing = $null -eq $created
    $needsBuild = $opts.Rebuild -or $missing
    if (-not $needsBuild) {
        $needsBuild = (Get-SandboxNewestMtime $manifest.ContextDir) -gt $created
    }

    if ($needsBuild -and $opts.NoBuild) {
        if ($missing) {
            Write-Error "sb: image $($manifest.Tag) is missing and -NoBuild was given"
            return
        }
        $needsBuild = $false
    }

    if ($needsBuild) {
        $dockerfilePath = Join-Path $manifest.ContextDir $manifest.Dockerfile
        & docker build -t $manifest.Tag -f $dockerfilePath $manifest.ContextDir
        if ($LASTEXITCODE -ne 0) {
            Write-Error "sb: build failed for $($manifest.Tag)"
            return
        }
    }

    Invoke-SandboxDocker $runArgs $runEnv
}

function Invoke-SandboxDocker {
    # Run `docker @runArgs` with the explicit env overrides set in the process
    # environment (so docker's `-e KEY` flags pick them up), restoring the previous
    # values afterward so the caller's session is left unchanged. Passthrough vars are
    # already present in the session and inherited by docker, so they are not touched.
    param([string[]]$RunArgs, $RunEnv)

    $saved = @{}
    foreach ($key in $RunEnv.Keys) {
        $saved[$key] = [Environment]::GetEnvironmentVariable($key)
        Set-Item -Path "Env:$key" -Value $RunEnv[$key]
    }
    try {
        & docker @RunArgs
    }
    finally {
        foreach ($key in $RunEnv.Keys) {
            if ($null -eq $saved[$key]) {
                Remove-Item -Path "Env:$key" -ErrorAction SilentlyContinue
            }
            else {
                Set-Item -Path "Env:$key" -Value $saved[$key]
            }
        }
    }
}

Set-Alias -Name sb -Value Invoke-Sandbox

Export-ModuleMember -Function Invoke-Sandbox -Alias sb
