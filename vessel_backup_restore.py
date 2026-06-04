"""
Vessel Backup & Restore Engine
Provides safe snapshot, recovery, and redeployment workflows for instances.

This module handles:
- Creating 7z backups of vessel instances (instances/[slug]/*)
- Restoring vessels from backup files
- Safely cleaning vessel folders for redeployment
- Tracking backup metadata
"""

import os
import shutil
import json
from datetime import datetime
from pathlib import Path

try:
    import py7zr
except ImportError:
    raise RuntimeError(
        "py7zr not found. Install with: pip install py7zr==0.21.1"
    )


def get_backup_dir(project_root: str) -> str:
    """Get or create the backups directory.

    Args:
        project_root: Root path of Kotodama project

    Returns:
        Path to backups directory
    """
    backup_dir = os.path.join(project_root, 'backups')
    os.makedirs(backup_dir, exist_ok=True)
    return backup_dir


def get_vessel_backup_dir(project_root: str, slug: str) -> str:
    """Get or create the vessel-specific backup subdirectory.

    Args:
        project_root: Root path of Kotodama project
        slug: Vessel slug

    Returns:
        Path to vessel backups directory
    """
    vessel_backup_dir = os.path.join(get_backup_dir(project_root), slug)
    os.makedirs(vessel_backup_dir, exist_ok=True)
    return vessel_backup_dir


def list_backups(project_root: str, slug: str) -> list[dict]:
    """List all available backups for a vessel.

    Args:
        project_root: Root path of Kotodama project
        slug: Vessel slug

    Returns:
        List of dicts with 'filename', 'timestamp', 'size_mb'
    """
    vessel_backup_dir = get_vessel_backup_dir(project_root, slug)
    backups = []

    if not os.path.isdir(vessel_backup_dir):
        return backups

    for fname in sorted(os.listdir(vessel_backup_dir), reverse=True):
        if not fname.endswith('.7z'):
            continue
        fpath = os.path.join(vessel_backup_dir, fname)
        size_mb = round(os.path.getsize(fpath) / (1024 * 1024), 2)
        # Parse timestamp from filename: {slug}_{YYYYMMDD_HHMMSS}.7z
        try:
            timestamp_str = fname.replace(f'{slug}_', '').replace('.7z', '')
            backups.append({
                'filename': fname,
                'timestamp': timestamp_str,
                'size_mb': size_mb,
                'path': fpath,
            })
        except Exception:
            pass

    return backups


def backup_vessel(project_root: str, slug: str) -> dict:
    """Create a 7z backup of a vessel instance.

    Backs up instances/[slug]/* into backups/[slug]/{slug}_{TIMESTAMP}.7z
    Excludes .git folder (submodule metadata is preserved separately).

    Args:
        project_root: Root path of Kotodama project
        slug: Vessel slug

    Returns:
        Dict with 'backup_file', 'size_mb', 'timestamp'

    Raises:
        FileNotFoundError: Vessel instance folder doesn't exist
        RuntimeError: Compression failed
    """
    instances_dir = os.path.join(project_root, 'instances')
    instance_path = os.path.join(instances_dir, slug)

    if not os.path.isdir(instance_path):
        raise FileNotFoundError(f"Vessel instance not found: {instance_path}")

    # Create timestamp: YYYYMMDD_HHMMSS
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    vessel_backup_dir = get_vessel_backup_dir(project_root, slug)
    backup_filename = f'{slug}_{timestamp}.7z'
    backup_path = os.path.join(vessel_backup_dir, backup_filename)

    # Use py7zr to compress everything inside instances/[slug]/*
    # Excludes .git folder (it's a submodule, preserved separately)
    try:
        with py7zr.SevenZipFile(backup_path, 'w') as archive:
            # Walk the instance folder and add files (skip .git)
            for root, dirs, files in os.walk(instance_path):
                # Modify dirs in-place to skip .git
                dirs[:] = [d for d in dirs if d != '.git']

                for file in files:
                    file_path = os.path.join(root, file)
                    # Arcname = relative path inside archive (no instance_path prefix)
                    arcname = os.path.relpath(file_path, instance_path)
                    archive.write(file_path, arcname)

    except Exception as e:
        # Clean up partial backup file if it exists
        if os.path.exists(backup_path):
            try:
                os.remove(backup_path)
            except Exception:
                pass
        raise RuntimeError(f"Failed to create backup: {e}")

    size_mb = round(os.path.getsize(backup_path) / (1024 * 1024), 2)
    return {
        'backup_file': backup_filename,
        'backup_path': backup_path,
        'size_mb': size_mb,
        'timestamp': timestamp,
    }


def restore_vessel(project_root: str, slug: str, backup_filename: str, skip_git: bool = True) -> dict:
    """Restore a vessel from a backup file.

    Extracts backup into instances/[slug]/ (creates folder if needed).
    By default, skips extracting .git (preserves submodule state).

    Args:
        project_root: Root path of Kotodama project
        slug: Vessel slug
        backup_filename: Backup filename (e.g., 'slug_20260604_120000.7z')
        skip_git: If True, .git folder is not restored (preserves submodule)

    Returns:
        Dict with 'status', 'files_restored', 'timestamp'

    Raises:
        FileNotFoundError: Backup file not found
        RuntimeError: Extraction failed
    """
    vessel_backup_dir = get_vessel_backup_dir(project_root, slug)
    backup_path = os.path.join(vessel_backup_dir, backup_filename)

    if not os.path.exists(backup_path):
        raise FileNotFoundError(f"Backup file not found: {backup_path}")

    instances_dir = os.path.join(project_root, 'instances')
    instance_path = os.path.join(instances_dir, slug)

    # Create instance folder if it doesn't exist
    os.makedirs(instance_path, exist_ok=True)

    # Extract 7z archive using py7zr
    try:
        files_restored = 0
        with py7zr.SevenZipFile(backup_path, 'r') as archive:
            # Extract all files except .git if skip_git=True
            namelist = archive.getnames()
            files_to_extract = namelist if not skip_git else [
                n for n in namelist if not n.startswith('.git')
            ]
            archive.extractall(path=instance_path, targets=files_to_extract)
            files_restored = len(files_to_extract)

    except Exception as e:
        raise RuntimeError(f"Failed to restore from backup: {e}")

    return {
        'status': 'restored',
        'backup_file': backup_filename,
        'instance_path': instance_path,
        'files_restored': files_restored,
        'skip_git': skip_git,
    }


def clean_vessel(project_root: str, slug: str, preserve_git: bool = True) -> dict:
    """Safely clean a vessel instance folder for redeployment.

    Removes instances/[slug]/* but optionally preserves .git (submodule metadata).

    Args:
        project_root: Root path of Kotodama project
        slug: Vessel slug
        preserve_git: If True, .git folder is preserved (keeps submodule state)

    Returns:
        Dict with 'status', 'slug', 'cleaned_at'

    Raises:
        FileNotFoundError: Instance folder doesn't exist
    """
    instances_dir = os.path.join(project_root, 'instances')
    instance_path = os.path.join(instances_dir, slug)

    if not os.path.isdir(instance_path):
        raise FileNotFoundError(f"Vessel instance not found: {instance_path}")

    # Preserve .git if requested (it's a git submodule)
    git_path = os.path.join(instance_path, '.git') if preserve_git else None
    git_backup = None

    if preserve_git and os.path.exists(git_path):
        git_backup = os.path.join(instance_path, '.git_temp_backup')
        shutil.copytree(git_path, git_backup)

    try:
        # Remove all contents except .git
        for item in os.listdir(instance_path):
            item_path = os.path.join(instance_path, item)
            if preserve_git and item == '.git':
                continue  # Skip .git, we'll restore it later

            if os.path.isdir(item_path):
                shutil.rmtree(item_path)
            else:
                os.remove(item_path)

        # Restore .git from backup if we saved it
        if git_backup and os.path.exists(git_backup):
            if os.path.exists(git_path):
                shutil.rmtree(git_path)
            shutil.move(git_backup, git_path)

    except Exception as e:
        # Restore .git backup on failure
        if git_backup and os.path.exists(git_backup):
            try:
                shutil.rmtree(git_path)
            except Exception:
                pass
            shutil.move(git_backup, git_path)
        raise RuntimeError(f"Failed to clean vessel folder: {e}")

    return {
        'status': 'cleaned',
        'slug': slug,
        'instance_path': instance_path,
        'preserve_git': preserve_git,
        'cleaned_at': datetime.now().isoformat(),
    }
