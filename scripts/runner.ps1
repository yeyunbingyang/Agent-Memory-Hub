<#
.SYNOPSIS
    Unified single-kernel Windows runner for Agent Memory Hub (PowerShell 5.1+, UTF-8).
    Supports check-env (0/10), install-env, start-webui (with Job Object + service.pid.json),
    stop-webui, menu, and -NonInteractive for external Tauri launch managers.
#>
param(
    [ValidateSet("menu", "check-env", "install-env", "start-webui", "stop-webui")]
    [string]$Action = "menu",
    [switch]$Setup,
    [switch]$Build,
    [switch]$NoBrowser,
    [switch]$NoScan,
    [switch]$NonInteractive,
    [ValidateRange(0, 65535)]
    [int]$Port = 0
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$Root             = Split-Path -Parent $PSScriptRoot
$VenvDir          = Join-Path $Root ".venv"
$VenvPython       = Join-Path $VenvDir "Scripts\python.exe"
$RequirementsFile = Join-Path $Root "app\backend\requirements.txt"
$WebDir           = Join-Path $Root "app\frontend"
$WebNodeModules   = Join-Path $WebDir "node_modules"
$WebDistIndex     = Join-Path $WebDir "dist\index.html"
$HubCliPy         = Join-Path $Root "app\backend\amh\hub_cli.py"
$BackendDir       = Join-Path $Root "app\backend"

$RuntimeRoot      = Join-Path $Root "runtime"
$LogDir           = Join-Path $RuntimeRoot "logs"
$StateDir         = Join-Path $RuntimeRoot "state"
$PidFile          = Join-Path $StateDir "service.pid.json"

New-Item -ItemType Directory -Force -Path $LogDir, $StateDir | Out-Null
$LogFile = Join-Path $LogDir ("{0}-{1}.log" -f (Get-Date -Format "yyyyMMdd-HHmmss"), $Action)

function Write-Log([string]$Message) {
    $line = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $Message
    Write-Host $line
    Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8
}

function Invoke-Checked([string]$FilePath, [string[]]$Arguments = @()) {
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed ($LASTEXITCODE): $FilePath $($Arguments -join ' ')"
    }
}

function Invoke-CheckEnv {
    $missingAuto = @()
    $missingManual = @()

    if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
        if (Get-Command python -ErrorAction SilentlyContinue) {
            $missingAuto += ".venv (can auto-create with python)"
        } else {
            $missingManual += "Python 3.11+ not found on PATH"
        }
    }
    if (-not (Test-Path -LiteralPath $WebDistIndex -PathType Leaf)) {
        if (Get-Command npm.cmd -ErrorAction SilentlyContinue) {
            $missingAuto += "web/dist/index.html (can auto-build with npm.cmd)"
        } else {
            $missingManual += "Node.js / npm.cmd not found on PATH for frontend build"
        }
    }

    if ($missingManual.Count -gt 0) {
        foreach ($m in $missingManual) { Write-Log "MANUAL_REQUIRED: $m" }
        return 1
    }
    if ($missingAuto.Count -gt 0) {
        foreach ($a in $missingAuto) { Write-Log "AUTO_FIXABLE: $a" }
        return 10
    }
    Write-Log "Environment check passed (.venv and web/dist ready)."
    return 0
}

function Invoke-InstallEnv {
    $needPip = $Setup.IsPresent
    if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
        $py = Get-Command python -ErrorAction SilentlyContinue
        if (-not $py) { throw "Python 3.11+ is required on PATH." }
        Write-Log "Creating Python venv at $VenvDir ..."
        Invoke-Checked $py.Source @("-m", "venv", $VenvDir)
        $needPip = $true
    }
    if ($needPip) {
        Write-Log "Installing Python requirements from $RequirementsFile ..."
        Invoke-Checked $VenvPython @("-m", "pip", "install", "-r", $RequirementsFile)
    }

    $needWeb = $Setup.IsPresent -or $Build.IsPresent -or (-not (Test-Path -LiteralPath $WebDistIndex -PathType Leaf))
    if ($needWeb) {
        $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
        if (-not $npm) { throw "Node.js (npm.cmd) is required to build frontend." }
        if ($Setup.IsPresent -or (-not (Test-Path -LiteralPath $WebNodeModules -PathType Container))) {
            Write-Log "Installing frontend dependencies (npm ci)..."
            Invoke-Checked $npm.Source @("--prefix", $WebDir, "ci")
        }
        Write-Log "Building frontend assets (npm run build)..."
        Invoke-Checked $npm.Source @("--prefix", $WebDir, "run", "build")
    }
    Write-Log "Install/prepare completed."
    return 0
}

function Invoke-StopWebUI {
    if (Test-Path -LiteralPath $PidFile -PathType Leaf) {
        try {
            $info = Get-Content -LiteralPath $PidFile -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($Port -gt 0 -and $info.port -and ([int]$info.port -ne $Port)) {
                Write-Log "Recorded PID port $($info.port) does not match requested -Port $Port; skipping."
                return 0
            }
            if ($info.shutdown_url) {
                try {
                    Write-Log "Requesting graceful shutdown: $($info.shutdown_url)"
                    Invoke-RestMethod -Method Post -Uri $info.shutdown_url -TimeoutSec 3 | Out-Null
                    Start-Sleep -Milliseconds 600
                } catch {
                    Write-Log "Graceful shutdown endpoint unreachable; falling back to process cleanup."
                }
            }
            if ($info.pid) {
                $proc = Get-Process -Id ([int]$info.pid) -ErrorAction SilentlyContinue
                if ($proc) {
                    Write-Log "Stopping Agent Hub process tree (PID=$($info.pid))..."
                    & taskkill /PID $info.pid /T /F 2>$null | Out-Null
                }
            }
        } catch {
            Write-Log "Warning while stopping recorded PID: $($_.Exception.Message)"
        } finally {
            Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
        }
        Write-Log "Agent Hub service stopped."
    } else {
        Write-Log "No active runtime/state/service.pid.json found."
    }
    return 0
}

function Enable-JobObjectType {
    if (-not ("Amh.Win32Job" -as [type])) {
        Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

namespace Amh {
    public static class Win32Job {
        private const int JobObjectExtendedLimitInformation = 9;
        private const uint JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000;

        [StructLayout(LayoutKind.Sequential)]
        struct JOBOBJECT_BASIC_LIMIT_INFORMATION {
            public long PerProcessUserTimeLimit;
            public long PerJobUserTimeLimit;
            public uint LimitFlags;
            public UIntPtr MinimumWorkingSetSize;
            public UIntPtr MaximumWorkingSetSize;
            public uint ActiveProcessLimit;
            public UIntPtr Affinity;
            public uint PriorityClass;
            public uint SchedulingClass;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct IO_COUNTERS {
            public ulong ReadOperationCount, WriteOperationCount, OtherOperationCount;
            public ulong ReadTransferCount, WriteTransferCount, OtherTransferCount;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION {
            public JOBOBJECT_BASIC_LIMIT_INFORMATION BasicLimitInformation;
            public IO_COUNTERS IoInfo;
            public UIntPtr ProcessMemoryLimit;
            public UIntPtr JobMemoryLimit;
            public UIntPtr PeakProcessMemoryUsed;
            public UIntPtr PeakJobMemoryUsed;
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        public static extern IntPtr CreateJobObject(IntPtr lpJobAttributes, string lpName);

        [DllImport("kernel32.dll")]
        public static extern bool SetInformationJobObject(IntPtr hJob, int infoClass, IntPtr lpInfo, uint cbInfo);

        [DllImport("kernel32.dll")]
        public static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);

        [DllImport("kernel32.dll")]
        public static extern bool CloseHandle(IntPtr hObject);

        public static IntPtr CreateKillOnCloseJob() {
            IntPtr hJob = CreateJobObject(IntPtr.Zero, null);
            if (hJob == IntPtr.Zero) return IntPtr.Zero;
            var info = new JOBOBJECT_EXTENDED_LIMIT_INFORMATION();
            info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            int len = Marshal.SizeOf(typeof(JOBOBJECT_EXTENDED_LIMIT_INFORMATION));
            IntPtr ptr = Marshal.AllocHGlobal(len);
            try {
                Marshal.StructureToPtr(info, ptr, false);
                SetInformationJobObject(hJob, JobObjectExtendedLimitInformation, ptr, (uint)len);
            } finally {
                Marshal.FreeHGlobal(ptr);
            }
            return hJob;
        }
    }
}
"@
    }
}

function Invoke-StartWebUI {
    $rc = Invoke-CheckEnv
    if ($rc -eq 10 -or $Setup.IsPresent -or $Build.IsPresent) {
        $rc = Invoke-InstallEnv
        if ($rc -ne 0) { return $rc }
        $rc = Invoke-CheckEnv
    }
    if ($rc -ne 0) { return $rc }

    $effectivePort = if ($Port -gt 0) { $Port } else { 8765 }
    if ($Port -gt 0) { $env:AMH_PORT = "$Port" }

    $argList = @("-B", "`"$HubCliPy`"", "start")
    if ($NoBrowser) { $argList += "--no-browser" }
    if ($NoScan)    { $argList += "--no-scan" }

    Enable-JobObjectType
    $job = [Amh.Win32Job]::CreateKillOnCloseJob()

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $VenvPython
    $psi.Arguments = ($argList -join " ")
    $psi.WorkingDirectory = $Root
    $psi.UseShellExecute = $false
    $psi.EnvironmentVariables["PYTHONUTF8"] = "1"
    $psi.EnvironmentVariables["PYTHONPATH"] = $BackendDir
    $psi.EnvironmentVariables["TEMP"] = $RuntimeRoot
    $psi.EnvironmentVariables["TMP"] = $RuntimeRoot

    Write-Log "Starting Agent Memory Hub WebUI (Port=$effectivePort)..."
    $proc = [System.Diagnostics.Process]::Start($psi)
    if ($job -ne [IntPtr]::Zero) {
        [void][Amh.Win32Job]::AssignProcessToJobObject($job, $proc.Handle)
    }

    $pidPayload = @{
        pid          = $proc.Id
        port         = $effectivePort
        mode         = "webui"
        shutdown_url = "http://127.0.0.1:$effectivePort/api/shutdown"
        started_at   = (Get-Date).ToString("o")
    } | ConvertTo-Json
    Set-Content -LiteralPath $PidFile -Value $pidPayload -Encoding UTF8

    try {
        $proc.WaitForExit()
        return $proc.ExitCode
    } finally {
        Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
        if ($job -ne [IntPtr]::Zero) {
            [void][Amh.Win32Job]::CloseHandle($job)
        }
    }
}

function Show-Menu {
    if ($NonInteractive) {
        Write-Log "Menu cannot run in -NonInteractive mode."
        return 2
    }
    Write-Host "=== Agent Memory Hub 控制菜单 ===" -ForegroundColor Cyan
    Write-Host "1. 启动 WebUI (start-webui)"
    Write-Host "2. 环境检查 (check-env)"
    Write-Host "3. 安装/重建环境与前端 (install-env)"
    Write-Host "4. 停止服务 (stop-webui)"
    Write-Host "0. 退出"
    $choice = Read-Host "请选择操作编号"
    switch ($choice) {
        "1" { return (Invoke-StartWebUI) }
        "2" { return (Invoke-CheckEnv) }
        "3" { $script:Setup = $true; return (Invoke-InstallEnv) }
        "4" { return (Invoke-StopWebUI) }
        default { return 0 }
    }
}

$sw = [System.Diagnostics.Stopwatch]::StartNew()
$exitCode = 0
try {
    $exitCode = switch ($Action) {
        "check-env"   { Invoke-CheckEnv }
        "install-env" { Invoke-InstallEnv }
        "start-webui" { Invoke-StartWebUI }
        "stop-webui"  { Invoke-StopWebUI }
        default       { Show-Menu }
    }
} catch {
    Write-Log "ERROR: $($_.Exception.Message)"
    $exitCode = 1
}
$sw.Stop()
Write-Log ("Action={0} ExitCode={1} ElapsedMs={2} Log={3}" -f $Action, $exitCode, $sw.ElapsedMilliseconds, $LogFile)
exit $exitCode
