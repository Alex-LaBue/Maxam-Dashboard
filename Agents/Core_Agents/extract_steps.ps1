# PowerShell script to extract all .zip files from numbered step folders
# Removes the archive files after successful extraction

$ErrorActionPreference = "Continue"

# Set the base directory
$baseDir = "C:\Users\Alex LaBue\Desktop\1SIX7\Maxam-Dashboard\Agents\Core_Agents"

$separator = "=" * 70
Write-Host $separator
Write-Host "Step Folders Zip Extraction Script"
Write-Host $separator
Write-Host "Base directory: $baseDir"
Write-Host ""

# Verify directory exists
if (-not (Test-Path $baseDir)) {
    Write-Host "Error: Directory does not exist: $baseDir" -ForegroundColor Red
    exit 1
}

# Find all step folders (pattern: "Step X_")
$stepFolders = Get-ChildItem -Path $baseDir -Directory | 
    Where-Object { $_.Name -match '^Step [0-9]+_' } | 
    Sort-Object { 
        if ($_.Name -match 'Step ([0-9]+)_') {
            [int]$matches[1]
        } else {
            999
        }
    }

if ($stepFolders.Count -eq 0) {
    Write-Host "No step folders found in $baseDir" -ForegroundColor Yellow
    exit
}

Write-Host "Found $($stepFolders.Count) step folder(s)"
Write-Host ""

$totalZips = 0
$successfulExtractions = 0
$successfulRemovals = 0

foreach ($stepFolder in $stepFolders) {
    Write-Host "Processing: $($stepFolder.Name)"
    
    # Find all .zip files in the step folder
    $zipFiles = Get-ChildItem -Path $stepFolder.FullName -Filter "*.zip" -File
    
    if ($zipFiles.Count -eq 0) {
        Write-Host "  No zip files found"
        Write-Host ""
        continue
    }
    
    $totalZips += $zipFiles.Count
    
    foreach ($zipFile in $zipFiles) {
        Write-Host "  Extracting: $($zipFile.Name)"
        
        try {
            # Extract to the same directory as the zip file
            Expand-Archive -Path $zipFile.FullName -DestinationPath $stepFolder.FullName -Force
            Write-Host "    [OK] Extracted to $($stepFolder.FullName)" -ForegroundColor Green
            $successfulExtractions++
            
            # Remove the zip file
            try {
                Remove-Item -Path $zipFile.FullName -Force
                Write-Host "    [OK] Removed archive: $($zipFile.Name)" -ForegroundColor Green
                $successfulRemovals++
            }
            catch {
                Write-Host "    [ERROR] Error removing $($zipFile.Name): $_" -ForegroundColor Red
            }
        }
        catch {
            Write-Host "    [ERROR] Error extracting $($zipFile.Name): $_" -ForegroundColor Red
        }
        
        Write-Host ""
    }
}

Write-Host $separator
Write-Host "Summary:"
Write-Host "  Total zip files found: $totalZips"
Write-Host "  Successfully extracted: $successfulExtractions"
Write-Host "  Successfully removed: $successfulRemovals"
Write-Host $separator

if ($successfulExtractions -eq $totalZips -and $successfulRemovals -eq $totalZips) {
    Write-Host ""
    Write-Host "[SUCCESS] All operations completed successfully!" -ForegroundColor Green
}
elseif ($successfulExtractions -lt $totalZips) {
    $failed = $totalZips - $successfulExtractions
    Write-Host ""
    Write-Host "[WARNING] $failed extraction(s) failed" -ForegroundColor Yellow
}
elseif ($successfulRemovals -lt $successfulExtractions) {
    $failed = $successfulExtractions - $successfulRemovals
    Write-Host ""
    Write-Host "[WARNING] $failed removal(s) failed" -ForegroundColor Yellow
}
