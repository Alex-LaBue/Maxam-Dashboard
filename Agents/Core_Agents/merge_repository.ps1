# PowerShell script to merge all step folders into a unified repository structure
# Uses Step 10's iq167-v5-ultra as the base and merges all services/components

$ErrorActionPreference = "Continue"

# Set the base directory
$baseDir = "C:\Users\Alex LaBue\Desktop\1SIX7\Maxam-Dashboard\Agents\Core_Agents"
$targetRepo = Join-Path $baseDir "iq167-v5-ultra"

Write-Host ("=" * 70)
Write-Host "Repository Merge Script"
Write-Host ("=" * 70)
Write-Host "Base directory: $baseDir"
Write-Host "Target repository: $targetRepo"
Write-Host ""

# Step 1: Use Step 10's iq167-v5-ultra as the base (most complete)
$step10Base = Join-Path $baseDir "Step 10_ Ultra Complete & Websocket\iq167-v5-ultra"

if (-not (Test-Path $step10Base)) {
    Write-Host "Error: Step 10 base directory not found: $step10Base" -ForegroundColor Red
    exit 1
}

Write-Host "[1/6] Copying base repository from Step 10..."
if (Test-Path $targetRepo) {
    Remove-Item -Path $targetRepo -Recurse -Force
}
Copy-Item -Path $step10Base -Destination $targetRepo -Recurse -Force
Write-Host "  [OK] Base repository copied" -ForegroundColor Green
Write-Host ""

# Step 2: Merge infrastructure files from Step 1 (if better/newer)
Write-Host "[2/6] Merging infrastructure files from Step 1..."
$step1Base = Join-Path $baseDir "Step 1_ Project Foundation & Infrastructure\iq167-v5-ultra"
if (Test-Path $step1Base) {
    $infraFiles = @("docker-compose.yml", "Makefile", ".env.example", ".gitignore")
    foreach ($file in $infraFiles) {
        $sourceFile = Join-Path $step1Base $file
        $targetFile = Join-Path $targetRepo $file
        if (Test-Path $sourceFile) {
            if (-not (Test-Path $targetFile) -or (Get-Item $sourceFile).LastWriteTime -gt (Get-Item $targetFile).LastWriteTime) {
                Copy-Item -Path $sourceFile -Destination $targetFile -Force
                Write-Host "  [OK] Merged: $file" -ForegroundColor Green
            }
        }
    }
    
    # Merge data/migrations if they exist
    $step1Migrations = Join-Path $step1Base "data\migrations"
    $targetMigrations = Join-Path $targetRepo "data\migrations"
    if (Test-Path $step1Migrations) {
        Get-ChildItem -Path $step1Migrations -File | ForEach-Object {
            $targetFile = Join-Path $targetMigrations $_.Name
            if (-not (Test-Path $targetFile)) {
                Copy-Item -Path $_.FullName -Destination $targetFile -Force
                Write-Host "  [OK] Merged migration: $($_.Name)" -ForegroundColor Green
            }
        }
    }
}
Write-Host ""

# Step 3: Merge all service folders from individual steps
Write-Host "[3/6] Merging service folders..."
$servicesDir = Join-Path $targetRepo "backend\services"

# Define service mappings: Step folder -> Service folder name
$serviceMappings = @{
    "Step 10_ Ultra Complete & Websocket\websocket-service" = "websocket-service"
    "Step 11_ Notification Service\notification-service" = "notification-service"
    "Step 12_ Backtesting Service\backtesting-service" = "backtesting-service"
    "Step 13_ Analytics\analytics-service" = "analytics-service"
    "Step 14_ Admin Service\admin-service" = "admin-service"
    "Step 16_ Wallet Service\wallet-service" = "wallet-service"
    "Step 18_ Feature Store Service\feature-store-service" = "feature-store-service"
    "Step 20_ Experiment Tracking Service\experiment-tracking-service" = "experiment-tracking-service"
    "Step 21_ Feature Store Service\feature-store-service" = "feature-store-service-v2"
    "Step 22_ Data Validation Service\data-validation-service" = "data-validation-service"
    "Step 23_ Workflow Organization Service\workflow-orchestration-service" = "workflow-orchestration-service"
}

foreach ($mapping in $serviceMappings.GetEnumerator()) {
    $sourcePath = Join-Path $baseDir $mapping.Key
    $serviceName = $mapping.Value
    $targetPath = Join-Path $servicesDir $serviceName
    
    if (Test-Path $sourcePath) {
        if (Test-Path $targetPath) {
            Write-Host "  [SKIP] Service already exists: $serviceName" -ForegroundColor Yellow
        } else {
            Copy-Item -Path $sourcePath -Destination $targetPath -Recurse -Force
            Write-Host "  [OK] Merged service: $serviceName" -ForegroundColor Green
        }
    }
}
Write-Host ""

# Step 4: Handle loose files from steps 15, 17, 19, 24, 25
Write-Host "[4/6] Handling loose service files..."

# Step 15: Auth Service (Python) - merge as auth-service-python
$step15Dir = Join-Path $baseDir "Step 15_ Auth Service"
if (Test-Path $step15Dir) {
    $step15Service = Join-Path $servicesDir "auth-service-python"
    if (-not (Test-Path $step15Service)) {
        New-Item -ItemType Directory -Path $step15Service -Force | Out-Null
        Get-ChildItem -Path $step15Dir -File | Where-Object { $_.Name -notlike "*.docx" } | ForEach-Object {
            Copy-Item -Path $_.FullName -Destination (Join-Path $step15Service $_.Name) -Force
        }
        Get-ChildItem -Path $step15Dir -Directory | ForEach-Object {
            Copy-Item -Path $_.FullName -Destination (Join-Path $step15Service $_.Name) -Recurse -Force
        }
        Write-Host "  [OK] Merged auth-service-python from Step 15" -ForegroundColor Green
    }
}

# Step 17: ML Training Service
$step17Dir = Join-Path $baseDir "Step 17_ ML Training Service"
if (Test-Path $step17Dir) {
    $step17Service = Join-Path $servicesDir "ml-training-service"
    if (-not (Test-Path $step17Service)) {
        New-Item -ItemType Directory -Path $step17Service -Force | Out-Null
        Get-ChildItem -Path $step17Dir -File | Where-Object { $_.Name -notlike "*.docx" } | ForEach-Object {
            Copy-Item -Path $_.FullName -Destination (Join-Path $step17Service $_.Name) -Force
        }
        Get-ChildItem -Path $step17Dir -Directory | ForEach-Object {
            Copy-Item -Path $_.FullName -Destination (Join-Path $step17Service $_.Name) -Recurse -Force
        }
        Write-Host "  [OK] Merged ml-training-service from Step 17" -ForegroundColor Green
    }
}

# Step 19: Model Registry Service
$step19Dir = Join-Path $baseDir "Step 19_ Model Registry Service"
if (Test-Path $step19Dir) {
    $step19Service = Join-Path $servicesDir "model-registry-service"
    if (-not (Test-Path $step19Service)) {
        New-Item -ItemType Directory -Path $step19Service -Force | Out-Null
        Get-ChildItem -Path $step19Dir -File | Where-Object { $_.Name -notlike "*.docx" } | ForEach-Object {
            Copy-Item -Path $_.FullName -Destination (Join-Path $step19Service $_.Name) -Force
        }
        Get-ChildItem -Path $step19Dir -Directory | ForEach-Object {
            Copy-Item -Path $_.FullName -Destination (Join-Path $step19Service $_.Name) -Recurse -Force
        }
        Write-Host "  [OK] Merged model-registry-service from Step 19" -ForegroundColor Green
    }
}

# Step 24: Notification Service (loose files - might be duplicate, but merge anyway)
$step24Dir = Join-Path $baseDir "Step 24_ Notification Service"
if (Test-Path $step24Dir) {
    $step24Service = Join-Path $servicesDir "notification-service-v2"
    if (-not (Test-Path $step24Service)) {
        New-Item -ItemType Directory -Path $step24Service -Force | Out-Null
        Get-ChildItem -Path $step24Dir -File | Where-Object { $_.Name -notlike "*.docx" } | ForEach-Object {
            Copy-Item -Path $_.FullName -Destination (Join-Path $step24Service $_.Name) -Force
        }
        Get-ChildItem -Path $step24Dir -Directory | ForEach-Object {
            Copy-Item -Path $_.FullName -Destination (Join-Path $step24Service $_.Name) -Recurse -Force
        }
        Write-Host "  [OK] Merged notification-service-v2 from Step 24" -ForegroundColor Green
    }
}

# Step 25: Admin Dashboard Service
$step25Dir = Join-Path $baseDir "Step 25_ Admin Dashboard Service"
if (Test-Path $step25Dir) {
    $step25Service = Join-Path $servicesDir "admin-dashboard-service"
    if (-not (Test-Path $step25Service)) {
        New-Item -ItemType Directory -Path $step25Service -Force | Out-Null
        Get-ChildItem -Path $step25Dir -File | Where-Object { $_.Name -notlike "*.docx" } | ForEach-Object {
            Copy-Item -Path $_.FullName -Destination (Join-Path $step25Service $_.Name) -Force
        }
        Get-ChildItem -Path $step25Dir -Directory | ForEach-Object {
            Copy-Item -Path $_.FullName -Destination (Join-Path $step25Service $_.Name) -Recurse -Force
        }
        Write-Host "  [OK] Merged admin-dashboard-service from Step 25" -ForegroundColor Green
    }
}
Write-Host ""

# Step 5: Merge Step 2's auth-service (Go) if it's different/better
Write-Host "[5/6] Checking Step 2 auth-service (Go)..."
$step2Auth = Join-Path $baseDir "Step 2_ Auth Service (Go)\iq167-v5-ultra\backend\services\auth-service"
$targetAuth = Join-Path $servicesDir "auth-service"
if (Test-Path $step2Auth) {
    # Compare and merge if Step 2 has newer/better files
    $step2Files = Get-ChildItem -Path $step2Auth -Recurse -File
    foreach ($file in $step2Files) {
        $relativePath = $file.FullName.Substring($step2Auth.Length + 1)
        $targetFile = Join-Path $targetAuth $relativePath
        if (-not (Test-Path $targetFile) -or $file.LastWriteTime -gt (Get-Item $targetFile).LastWriteTime) {
            $targetDir = Split-Path $targetFile -Parent
            if (-not (Test-Path $targetDir)) {
                New-Item -ItemType Directory -Path $targetDir -Force | Out-Null
            }
            Copy-Item -Path $file.FullName -Destination $targetFile -Force
        }
    }
    Write-Host "  [OK] Merged auth-service updates from Step 2" -ForegroundColor Green
}
Write-Host ""

# Step 6: Remove all numbered step folders
Write-Host "[6/6] Removing numbered step folders..."
$stepFolders = Get-ChildItem -Path $baseDir -Directory | Where-Object { $_.Name -match '^Step [0-9]+_' }

$removedCount = 0
foreach ($folder in $stepFolders) {
    try {
        Remove-Item -Path $folder.FullName -Recurse -Force
        Write-Host "  [OK] Removed: $($folder.Name)" -ForegroundColor Green
        $removedCount++
    }
    catch {
        Write-Host "  [ERROR] Failed to remove: $($folder.Name) - $_" -ForegroundColor Red
    }
}

Write-Host ""
Write-Host ("=" * 70)
Write-Host "Merge Complete!"
Write-Host ("=" * 70)
Write-Host "Repository location: $targetRepo"
Write-Host "Step folders removed: $removedCount"
Write-Host ""
Write-Host "[SUCCESS] Unified repository created successfully!" -ForegroundColor Green
Write-Host ""

# List the final structure
Write-Host "Repository structure:"
Write-Host "  backend/services/"
$services = Get-ChildItem -Path $servicesDir -Directory | Sort-Object Name
foreach ($service in $services) {
    Write-Host "    - $($service.Name)"
}

