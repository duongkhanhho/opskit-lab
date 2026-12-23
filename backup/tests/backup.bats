#!/usr/bin/env bats
# Tests for opskit-backup. Needs Linux (GNU stat, flock) and rsync; runs as any user.
# Note: `! cmd` does not fail a bats test; use `run cmd` and check $status.

setup() {
  BIN="$BATS_TEST_DIRNAME/../opskit-backup"
  SRC="$BATS_TEST_TMPDIR/src"
  DEST="$BATS_TEST_TMPDIR/dest"
  CONF="$BATS_TEST_TMPDIR/backup.conf"
  LOCK="$BATS_TEST_TMPDIR/lock"
  mkdir -p "$SRC/sub"
  echo one >"$SRC/a.txt"
  echo two >"$SRC/sub/b.txt"
  write_config
}

# write_config [extra config lines...]
write_config() {
  {
    echo "SOURCES=(\"$SRC\")"
    echo "DEST=\"$DEST\""
    echo "KEEP=7"
    echo "LOCK_FILE=\"$LOCK\""
    printf '%s\n' "$@"
  } >"$CONF"
  chmod 600 "$CONF"
}

# snap STAMP: take a snapshot with a fixed name
snap() {
  OPSKIT_STAMP=$1 "$BIN" -c "$CONF" run
}

# path of a source file inside a snapshot (--relative keeps the full path)
in_snap() {
  echo "$DEST/$1$SRC/$2"
}

snapshots() {
  find "$DEST" -mindepth 1 -maxdepth 1 -printf '%f\n' | sort
}

@test "help and unknown command" {
  run "$BIN" --help
  [ "$status" -eq 0 ]
  [[ $output == *"usage: opskit-backup"* ]]
  run "$BIN" frobnicate
  [ "$status" -eq 2 ]
  [[ $output == *"unknown command: frobnicate"* ]]
}

@test "missing config is a configuration error" {
  run "$BIN" -c "$BATS_TEST_TMPDIR/nope.conf" run
  [ "$status" -eq 2 ]
  [[ $output == *"config not found"* ]]
}

@test "config writable by group or others is refused" {
  chmod 620 "$CONF"
  run "$BIN" -c "$CONF" run
  [ "$status" -eq 2 ]
  [[ $output == *"writable by group or others"* ]]
  chmod 602 "$CONF"
  run "$BIN" -c "$CONF" run
  [ "$status" -eq 2 ]
  [ ! -e "$DEST" ]
}

@test "KEEP=0 is refused" {
  write_config "KEEP=0"
  run "$BIN" -c "$CONF" run
  [ "$status" -eq 2 ]
  [[ $output == *"KEEP must be a positive integer"* ]]
}

@test "first snapshot, latest link, no partial left" {
  run snap 20260101T000001Z
  [ "$status" -eq 0 ]
  [ "$(cat "$(in_snap 20260101T000001Z a.txt)")" = one ]
  [ "$(readlink "$DEST/latest")" = 20260101T000001Z ]
  [ "$(snapshots)" = "$(printf '20260101T000001Z\nlatest')" ]
}

@test "unchanged files share inodes, a changed file does not" {
  snap 20260101T000001Z
  echo changed >"$SRC/a.txt"
  snap 20260101T000002Z
  [ "$(stat -c %i "$(in_snap 20260101T000001Z sub/b.txt)")" = \
    "$(stat -c %i "$(in_snap 20260101T000002Z sub/b.txt)")" ]
  [ "$(stat -c %i "$(in_snap 20260101T000001Z a.txt)")" != \
    "$(stat -c %i "$(in_snap 20260101T000002Z a.txt)")" ]
  [ "$(cat "$(in_snap 20260101T000002Z a.txt)")" = changed ]
}

@test "a deleted source file is only missing from the next snapshot" {
  snap 20260101T000001Z
  rm "$SRC/a.txt"
  snap 20260101T000002Z
  [ -f "$(in_snap 20260101T000001Z a.txt)" ]
  [ ! -e "$(in_snap 20260101T000002Z a.txt)" ]
}

@test "retention keeps the newest KEEP snapshots" {
  write_config "KEEP=2"
  snap 20260101T000001Z
  snap 20260101T000002Z
  snap 20260101T000003Z
  [ "$(snapshots)" = "$(printf '20260101T000002Z\n20260101T000003Z\nlatest')" ]
  [ "$(readlink "$DEST/latest")" = 20260101T000003Z ]
}

@test "retention never touches names that are not snapshots" {
  write_config "KEEP=1"
  mkdir -p "$DEST/keep-me" "$DEST/2026" "$DEST/20250101T000000Z.old"
  echo note >"$DEST/notes.txt"
  snap 20260101T000001Z
  snap 20260101T000002Z
  [ -d "$DEST/keep-me" ]
  [ -d "$DEST/2026" ]
  [ -d "$DEST/20250101T000000Z.old" ]
  [ -f "$DEST/notes.txt" ]
  [ ! -e "$DEST/20260101T000001Z" ]
}

@test "dry run changes nothing" {
  run "$BIN" -c "$CONF" --dry-run run
  [ "$status" -eq 0 ]
  [ ! -e "$DEST" ]
  write_config "KEEP=1"
  snap 20260101T000001Z
  echo changed >"$SRC/a.txt"
  before=$(find "$DEST" -printf '%p %i %s\n' | sort)
  run "$BIN" -c "$CONF" run -n
  [ "$status" -eq 0 ]
  [[ $output == *"would create snapshot"* ]]
  [[ $output == *"would delete snapshot 20260101T000001Z"* ]]
  [ "$(find "$DEST" -printf '%p %i %s\n' | sort)" = "$before" ]
}

@test "a held lock exits 75" {
  exec 8>"$LOCK"
  flock 8
  run snap 20260101T000001Z
  exec 8>&-
  [ "$status" -eq 75 ]
  [ ! -e "$DEST" ]
}

@test "a failed rsync leaves no partial snapshot" {
  write_config "SOURCES+=(/nonexistent/opskit-test)"
  run snap 20260101T000001Z
  [ "$status" -eq 1 ]
  [[ $output == *"rsync failed"* ]]
  [ -z "$(snapshots)" ]
}

@test "an existing snapshot name is refused" {
  snap 20260101T000001Z
  run snap 20260101T000001Z
  [ "$status" -eq 1 ]
  [[ $output == *"already exists"* ]]
}

@test "list shows every snapshot and a total" {
  snap 20260101T000001Z
  snap 20260101T000002Z
  run "$BIN" -c "$CONF" list
  [ "$status" -eq 0 ]
  [[ $output == *20260101T000001Z* ]]
  [[ $output == *20260101T000002Z* ]]
  [[ $output == *total* ]]
}

@test "verify an intact snapshot" {
  snap 20260101T000001Z
  run "$BIN" -c "$CONF" verify 2
  [ "$status" -eq 0 ]
  [[ $output == *"2 match, 0 changed since backup, 0 deleted since backup, 0 bad"* ]]
}

@test "verify skips a file changed since the backup" {
  snap 20260101T000001Z
  echo changed >"$SRC/a.txt"
  touch -d '2030-01-01 00:00:00' "$SRC/a.txt"
  run "$BIN" -c "$CONF" verify 2
  [ "$status" -eq 0 ]
  [[ $output == *"1 match, 1 changed since backup"* ]]
}

@test "verify detects a corrupted snapshot" {
  snap 20260101T000001Z
  copy=$(in_snap 20260101T000001Z a.txt)
  mtime=$(stat -c %Y "$copy")
  echo corrupted >"$copy"
  touch -d "@$mtime" "$copy" # same mtime: only the content can tell
  run "$BIN" -c "$CONF" verify 2
  [ "$status" -eq 1 ]
  [[ $output == *"BAD: content differs: $SRC/a.txt"* ]]
  [[ $output == *"1 bad"* ]]
}
