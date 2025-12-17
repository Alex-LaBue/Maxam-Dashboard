#!/usr/bin/env python3
"""
Extract all .zip files from numbered step folders in Core_Agents directory.
Removes the archive files after successful extraction.
"""

import os
import zipfile
import re
from pathlib import Path
from typing import List, Tuple


def find_step_folders(base_dir: Path) -> List[Path]:
    """Find all numbered step folders (e.g., 'Step 1_', 'Step 2_', etc.)."""
    step_folders = []
    pattern = re.compile(r'^Step \d+_')
    
    for item in base_dir.iterdir():
        if item.is_dir() and pattern.match(item.name):
            step_folders.append(item)
    
    # Sort by step number for consistent processing
    step_folders.sort(key=lambda x: int(re.search(r'Step (\d+)_', x.name).group(1)))
    return step_folders


def find_zip_files(directory: Path) -> List[Path]:
    """Find all .zip files in the given directory."""
    return [f for f in directory.iterdir() if f.is_file() and f.suffix.lower() == '.zip']


def extract_zip(zip_path: Path, extract_to: Path = None) -> bool:
    """
    Extract a zip file to the specified directory (or same directory as zip).
    Returns True if successful, False otherwise.
    """
    if extract_to is None:
        extract_to = zip_path.parent
    
    try:
        print(f"  Extracting: {zip_path.name}")
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            # Get list of all files in the zip
            file_list = zip_ref.namelist()
            
            # Extract all files
            zip_ref.extractall(extract_to)
            
            # Print summary
            print(f"    ✓ Extracted {len(file_list)} file(s) to {extract_to}")
            return True
    except zipfile.BadZipFile:
        print(f"    ✗ Error: {zip_path.name} is not a valid zip file")
        return False
    except Exception as e:
        print(f"    ✗ Error extracting {zip_path.name}: {str(e)}")
        return False


def remove_zip(zip_path: Path) -> bool:
    """Remove the zip file after successful extraction."""
    try:
        zip_path.unlink()
        print(f"    ✓ Removed archive: {zip_path.name}")
        return True
    except Exception as e:
        print(f"    ✗ Error removing {zip_path.name}: {str(e)}")
        return False


def process_step_folders(base_dir: Path) -> Tuple[int, int, int]:
    """
    Process all step folders: extract zip files and remove archives.
    Returns: (total_zips, successful_extractions, successful_removals)
    """
    step_folders = find_step_folders(base_dir)
    
    if not step_folders:
        print(f"No step folders found in {base_dir}")
        return 0, 0, 0
    
    print(f"Found {len(step_folders)} step folder(s)\n")
    
    total_zips = 0
    successful_extractions = 0
    successful_removals = 0
    
    for step_folder in step_folders:
        print(f"Processing: {step_folder.name}")
        zip_files = find_zip_files(step_folder)
        
        if not zip_files:
            print(f"  No zip files found\n")
            continue
        
        total_zips += len(zip_files)
        
        for zip_file in zip_files:
            if extract_zip(zip_file):
                successful_extractions += 1
                if remove_zip(zip_file):
                    successful_removals += 1
            print()  # Empty line for readability
    
    return total_zips, successful_extractions, successful_removals


def main():
    """Main entry point."""
    # Get the script's directory (Core_Agents)
    script_dir = Path(__file__).parent.absolute()
    
    print("=" * 70)
    print("Step Folders Zip Extraction Script")
    print("=" * 70)
    print(f"Base directory: {script_dir}\n")
    
    total_zips, successful_extractions, successful_removals = process_step_folders(script_dir)
    
    print("=" * 70)
    print("Summary:")
    print(f"  Total zip files found: {total_zips}")
    print(f"  Successfully extracted: {successful_extractions}")
    print(f"  Successfully removed: {successful_removals}")
    print("=" * 70)
    
    if successful_extractions == total_zips and successful_removals == total_zips:
        print("\n✓ All operations completed successfully!")
    elif successful_extractions < total_zips:
        print(f"\n⚠ Warning: {total_zips - successful_extractions} extraction(s) failed")
    elif successful_removals < successful_extractions:
        print(f"\n⚠ Warning: {successful_extractions - successful_removals} removal(s) failed")


if __name__ == "__main__":
    main()

