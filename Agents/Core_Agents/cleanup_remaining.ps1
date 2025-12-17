# Clean up any remaining step folders
$baseDir = "C:\Users\Alex LaBue\Desktop\1SIX7\Maxam-Dashboard\Agents\Core_Agents"

$stepFolders = Get-ChildItem -Path $baseDir -Directory | Where-Object { $_.Name -match '^Step [0-9]+_' }

Write-Host "Found $($stepFolders.Count) remaining step folder(s) to remove"
Write-Host ""

foreach ($folder in $stepFolders) {
    Write-Host "Attempting to remove: $($folder.Name)"
    try {
        # Try to remove files first, then directories
        Get-ChildItem -Path $folder.FullName -Recurse -File -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
        Get-ChildItem -Path $folder.FullName -Recurse -Directory -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
        Remove-Item -Path $folder.FullName -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "  [OK] Removed: $($folder.Name)" -ForegroundColor Green
    }
    catch {
        Write-Host "  [WARNING] Could not fully remove: $($folder.Name) - $_" -ForegroundColor Yellow
        # Try to rename it instead
        try {
            $newName = $folder.FullName + "_TO_DELETE"
            Rename-Item -Path $folder.FullName -NewName $newName -ErrorAction SilentlyContinue
            Write-Host "  [INFO] Renamed to: $newName" -ForegroundColor Cyan
        }
        catch {
            Write-Host "  [ERROR] Could not rename either" -ForegroundColor Red
        }
    }
}

Write-Host ""
Write-Host "Cleanup complete!"

