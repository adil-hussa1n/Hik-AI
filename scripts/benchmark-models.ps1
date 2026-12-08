# HIK-AI â€” Run YOLO26 Hardware Benchmarks
param(
    [string]$VideoPath = "",
    [int]$ImgSz = 640,
    [int]$Samples = 25
)
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PyExe = Join-Path $RootDir ".venv\Scripts\python.exe"
$env:YOLO_CONFIG_DIR = Join-Path $RootDir ".cache\ultralytics"
$env:TORCH_HOME = Join-Path $RootDir ".cache\torch"

$argsList = @((Join-Path $RootDir "ai\benchmarks\run_benchmark.py"), "--models", "yolo26n", "yolo26s", "--imgsz", "$ImgSz", "--samples", "$Samples", "--out", (Join-Path $RootDir "storage\exports\benchmark_latest.json"))
if ($VideoPath) {
    $argsList += @("--video", $VideoPath)
}
& $PyExe @argsList
