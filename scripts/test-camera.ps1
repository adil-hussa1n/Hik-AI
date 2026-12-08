# HIK-AI â€” Interactive Credential-Safe Hikvision RTSP Connection Tester
param(
    [Parameter(Mandatory=$true)][string]$IpAddress,
    [int]$RtspPort = 554,
    [string]$Username = "admin",
    [int]$Channel = 1,
    [ValidateSet("main","sub")][string]$StreamType = "sub",
    [ValidateSet("tcp","udp")][string]$Transport = "tcp",
    [string]$CustomPath = ""
)

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PyExe = Join-Path $RootDir ".venv\Scripts\python.exe"
if (!(Test-Path $PyExe)) { throw "Run .\scripts\setup.ps1 first." }

$secPass = Read-Host "Enter camera password for '$Username@$IpAddress' (input hidden)" -AsSecureString
$bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secPass)
try {
    $plainPass = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    $env:hik_ai_TEST_PASS = $plainPass
} finally {
    [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
}

$pyCode = @"
import json, os, sys
sys.path.insert(0, 'backend')
from app.cameras.rtsp import build_hikvision_rtsp_url
from app.cameras.tester import test_rtsp_connection

url = build_hikvision_rtsp_url(
    ip_address='$IpAddress',
    rtsp_port=$RtspPort,
    username='$Username',
    password=os.environ.pop('hik_ai_TEST_PASS', ''),
    camera_channel=$Channel,
    stream_type='$StreamType',
    custom_path='$CustomPath' or None,
)
res = test_rtsp_connection(url, transport='$Transport')
out = {
    'success': res.success,
    'redacted_url': res.redacted_url,
    'reachable': res.reachable,
    'rtsp_port_open': res.rtsp_port_open,
    'authenticated': res.authenticated,
    'stream_decoded': res.stream_decoded,
    'width': res.width,
    'height': res.height,
    'codec': res.codec,
    'fps': res.fps,
    'connect_latency_ms': res.connect_latency_ms,
    'time_to_first_frame_ms': res.time_to_first_frame_ms,
    'error_code': res.error_code,
    'error_message': res.error_message,
}
print(json.dumps(out, indent=2))
"@

Push-Location $RootDir
& $PyExe -c $pyCode
Pop-Location
Remove-Item Env:\hik_ai_TEST_PASS -ErrorAction SilentlyContinue
