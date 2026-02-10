# -*- coding: utf-8 -*-
"""
Sort Files by Creation Date
============================
Trie tous les fichiers d'un dossier (et sous-dossiers) dans une structure:
    destination/YYYY-MM/fichier.ext

Utilise dans cet ordre de priorité:
1. Date EXIF (pour les photos)
2. Date de modification du fichier
3. Date de création du fichier

Usage:
    python sort_files_by_date.py <source> <destination>
    python sort_files_by_date.py <source> <destination> --move
    python sort_files_by_date.py <source> <destination> --dry-run
    python sort_files_by_date.py <source> <destination> --no-duplicates
    python sort_files_by_date.py <source> <destination> --clean-empty

Options:
    --move            Déplacer les fichiers au lieu de copier (par défaut: copie)
    --dry-run         Afficher ce qui serait fait sans rien toucher
    --no-duplicates      Ignorer les fichiers dupliqués (même nom + taille + hash SHA-256)
    --delete-duplicates  Supprimer les doublons de la source (garde la version en destination)
    --clean-empty        Supprimer les dossiers vides dans la source après le tri
    --verbose            Afficher le détail de chaque fichier traité
"""

import os
import sys
import hashlib
import shutil
import platform
from datetime import datetime
from pathlib import Path

# Forcer la sortie en UTF-8 sur Windows
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

# Extensions images qui peuvent contenir des données EXIF
EXIF_EXTENSIONS = {'.jpg', '.jpeg', '.tiff', '.tif', '.heic', '.heif', '.png', '.webp'}


def get_exif_date(filepath):
    """Essaie de lire la date EXIF d'une image."""
    try:
        from PIL import Image
        from PIL.ExifTags import Base as ExifBase

        with Image.open(filepath) as img:
            exif_data = img.getexif()
            if exif_data:
                # Chercher DateTimeOriginal (36867) ou DateTime (306)
                for tag_id in [36867, 36868, 306]:
                    date_str = exif_data.get(tag_id)
                    if date_str:
                        return datetime.strptime(str(date_str), "%Y:%m:%d %H:%M:%S")
    except Exception:
        pass
    return None


def sha256_hash(filepath, buf_size=65536, max_bytes=0):
    """Calcule le hash SHA-256 d'un fichier. Si max_bytes > 0, ne lit que les premiers octets."""
    h = hashlib.sha256()
    read_total = 0
    with open(filepath, "rb") as f:
        while True:
            to_read = buf_size if max_bytes == 0 else min(buf_size, max_bytes - read_total)
            data = f.read(to_read)
            if not data:
                break
            h.update(data)
            read_total += len(data)
            if max_bytes and read_total >= max_bytes:
                break
    return h.hexdigest()


def is_duplicate(src_path, dest_dir):
    """Vérifie si un fichier identique existe déjà dans dest_dir (nom + taille + hash partiel + hash complet)."""
    candidate = dest_dir / src_path.name
    if not candidate.exists():
        return False
    if candidate.stat().st_size != src_path.stat().st_size:
        return False
    # Hash partiel (premier 1 Mo) pour éliminer rapidement les faux positifs
    if sha256_hash(src_path, max_bytes=1048576) != sha256_hash(candidate, max_bytes=1048576):
        return False
    # Hash complet seulement si le fichier dépasse 1 Mo
    if src_path.stat().st_size > 1048576:
        return sha256_hash(src_path) == sha256_hash(candidate)
    return True


def get_file_date(filepath):
    """
    Récupère la meilleure date disponible pour un fichier.
    Priorité: EXIF > date de modification > date de création
    """
    path = Path(filepath)

    # 1. Essayer EXIF pour les images
    if path.suffix.lower() in EXIF_EXTENSIONS:
        exif_date = get_exif_date(filepath)
        if exif_date:
            return exif_date, "EXIF"

    # 2. Date de modification
    mtime = os.path.getmtime(filepath)

    # 3. Date de création (Windows) ou metadata change (Linux/Mac)
    if platform.system() == "Windows":
        ctime = os.path.getctime(filepath)
        # Prendre la plus ancienne entre création et modification
        best_time = min(mtime, ctime)
    else:
        stat = os.stat(filepath)
        # Sur macOS, st_birthtime existe
        if hasattr(stat, 'st_birthtime'):
            best_time = min(mtime, stat.st_birthtime)
        else:
            best_time = mtime

    return datetime.fromtimestamp(best_time), "filesystem"


def handle_duplicate_name(dest_path):
    """Si le fichier existe déjà, ajoute un suffixe _1, _2, etc."""
    if not dest_path.exists():
        return dest_path

    stem = dest_path.stem
    suffix = dest_path.suffix
    parent = dest_path.parent
    counter = 1

    while True:
        new_name = f"{stem}_{counter}{suffix}"
        new_path = parent / new_name
        if not new_path.exists():
            return new_path
        counter += 1


def clean_empty_dirs(source):
    """Supprime les dossiers vides dans source (bottom-up). Retourne le nombre supprimé."""
    removed = 0
    skipped = 0
    for dirpath, dirnames, filenames in os.walk(str(source), topdown=False):
        if dirpath == str(source):
            continue
        if not os.listdir(dirpath):
            try:
                os.rmdir(dirpath)
                removed += 1
            except PermissionError:
                skipped += 1
    return removed, skipped


def sort_files(source, destination, move=False, dry_run=False,
               no_duplicates=False, delete_duplicates=False,
               clean_empty=False, verbose=False):
    """Trie les fichiers du dossier source vers la destination par date."""
    source = Path(source).resolve()
    destination = Path(destination).resolve()

    if not source.exists():
        print(f"❌ Erreur: Le dossier source n'existe pas: {source}")
        sys.exit(1)

    # Vérifier si Pillow est installé (pour EXIF)
    has_pillow = False
    try:
        from PIL import Image
        has_pillow = True
    except ImportError:
        print("⚠️  Pillow non installé. Les dates EXIF ne seront pas lues.")
        print("   Pour l'installer: pip install Pillow\n")

    # Collecter tous les fichiers
    files = [f for f in source.rglob("*") if f.is_file()]

    if not files:
        print("⚠️  Aucun fichier trouvé dans le dossier source.")
        return

    print(f"📁 Source:      {source}")
    print(f"📂 Destination: {destination}")
    print(f"📊 Fichiers:    {len(files)}")
    print(f"⚙️  Mode:        {'DÉPLACER' if move else 'COPIER'}")
    if dry_run:
        print("🔍 MODE DRY-RUN: Aucun fichier ne sera touché\n")
    print("-" * 60)

    stats = {"success": 0, "skipped": 0, "duplicates": 0, "errors": 0, "exif": 0, "filesystem": 0}

    try:
        for i, filepath in enumerate(files, 1):
            try:
                # Ignorer les fichiers dans le dossier destination
                if str(filepath).startswith(str(destination)):
                    continue

                # Obtenir la date
                file_date, date_source = get_file_date(filepath)

                if date_source == "EXIF":
                    stats["exif"] += 1
                else:
                    stats["filesystem"] += 1

                # Construire le chemin de destination
                folder_name = f"{file_date.year}-{file_date.month:02d}"
                dest_dir = destination / folder_name

                # Vérifier les doublons si demandé
                if (no_duplicates or delete_duplicates) and is_duplicate(filepath, dest_dir):
                    if delete_duplicates and not dry_run:
                        filepath.unlink()
                        if verbose:
                            print(f"[{i}/{len(files)}] {filepath.name} → DOUBLON supprimé")
                    else:
                        if verbose:
                            print(f"[{i}/{len(files)}] {filepath.name} → DOUBLON ignoré")
                    stats["duplicates"] += 1
                    continue

                dest_path = handle_duplicate_name(dest_dir / filepath.name)

                # Afficher la progression
                if verbose:
                    print(f"[{i}/{len(files)}] {filepath.name} → {folder_name}/ ({date_source})")
                else:
                    print(f"\r  Progression: {i}/{len(files)}", end="", flush=True)

                if not dry_run:
                    dest_dir.mkdir(parents=True, exist_ok=True)
                    if move:
                        shutil.move(str(filepath), str(dest_path))
                    else:
                        shutil.copy2(str(filepath), str(dest_path))

                stats["success"] += 1

            except Exception as e:
                if verbose:
                    print(f"  ❌ Erreur: {filepath.name} - {e}")
                stats["errors"] += 1
    except KeyboardInterrupt:
        print("\n\n⛔ Interrompu par l'utilisateur.")

    if not verbose:
        print()  # saut de ligne après la progression

    # Nettoyage des dossiers vides
    empty_removed = 0
    empty_skipped = 0
    if clean_empty and not dry_run:
        empty_removed, empty_skipped = clean_empty_dirs(source)

    # Résumé
    print("\n" + "=" * 60)
    print("📋 RÉSUMÉ")
    print("=" * 60)
    print(f"  ✅ Traités:        {stats['success']}")
    print(f"  📷 Date EXIF:      {stats['exif']}")
    print(f"  📅 Date fichier:   {stats['filesystem']}")
    if no_duplicates or delete_duplicates:
        label = "supprimés" if delete_duplicates else "ignorés"
        print(f"  🔁 Doublons ({label}): {stats['duplicates']}")
    print(f"  ❌ Erreurs:        {stats['errors']}")
    if clean_empty:
        print(f"  🧹 Dossiers vides: {empty_removed}")
        if empty_skipped:
            print(f"  🚫 Dossiers ignorés (accès refusé): {empty_skipped}")

    if dry_run:
        print("\n💡 C'était un dry-run. Relance sans --dry-run pour exécuter.")


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        print("\nExemples:")
        print('  python sort_files_by_date.py "D:\\MesPhotos" "E:\\PhotosTriées"')
        print('  python sort_files_by_date.py "D:\\MesPhotos" "E:\\PhotosTriées" --move')
        print('  python sort_files_by_date.py "D:\\MesPhotos" "E:\\PhotosTriées" --dry-run')
        print('  python sort_files_by_date.py "D:\\MesPhotos" "E:\\PhotosTriées" --no-duplicates')
        print('  python sort_files_by_date.py "D:\\MesPhotos" "E:\\PhotosTriées" --delete-duplicates')
        print('  python sort_files_by_date.py "D:\\MesPhotos" "E:\\PhotosTriées" --clean-empty')
        print('  python sort_files_by_date.py "D:\\MesPhotos" "E:\\PhotosTriées" --verbose')
        sys.exit(1)

    source = sys.argv[1]
    destination = sys.argv[2]

    move = "--move" in sys.argv
    dry_run = "--dry-run" in sys.argv
    no_duplicates = "--no-duplicates" in sys.argv
    delete_duplicates = "--delete-duplicates" in sys.argv
    clean_empty = "--clean-empty" in sys.argv
    verbose = "--verbose" in sys.argv

    # Confirmation avant de déplacer
    if move and not dry_run:
        print(f"⚠️  Tu vas DÉPLACER les fichiers de:\n   {source}\n   vers:\n   {destination}")
        response = input("\nContinuer? (oui/non): ").strip().lower()
        if response not in ("oui", "o", "yes", "y"):
            print("Annulé.")
            sys.exit(0)

    sort_files(source, destination, move=move, dry_run=dry_run,
               no_duplicates=no_duplicates, delete_duplicates=delete_duplicates,
               clean_empty=clean_empty, verbose=verbose)


if __name__ == "__main__":
    main()
