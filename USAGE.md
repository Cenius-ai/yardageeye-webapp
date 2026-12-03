# Using YardageEye

Everything below is copy-pasteable and runs offline. Output shown is real; the store in the
examples is `./yardageeye-data.json` unless a command passes `--store`.

## 1. Stock a colorway

```console
$ python3 yardageeye.py add --colorway "Kona Sky" --yards 3
Added 3 yd to Kona Sky - 3 yd on hand
New bolt in the store.

$ python3 yardageeye.py add --colorway "kona sky" --yards 2
Added 2 yd to Kona Sky - 5 yd on hand
Topped up the existing bolt.
```

Colorways are keyed case-insensitively and the **first spelling is kept**, so `kona sky`
tops up `Kona Sky` instead of creating a duplicate row.

A per-bolt threshold overrides the stored default for that colorway:

```console
$ python3 yardageeye.py add --colorway "Grunge Matcha" --yards 0.7 --low 1.5
Added 0.7 yd to Grunge Matcha - 0.7 yd on hand
At or below 1.5 yd - see: yardageeye.py low
```

## 2. Read the shelf

```console
$ python3 yardageeye.py list
Bolts on hand
Colorway                 On hand  Low at  Status
────────────────────────────────────────────────
Bella Solid Charcoal        6 yd    2 yd  ok
Grunge Matcha             0.7 yd  1.5 yd  LOW
Kona Sky                    5 yd    2 yd  ok
Kona Snow                1.75 yd    2 yd  LOW
────────────────────────────────────────────────
4 bolts - 2 low - low threshold 2 yd - store: /home/you/yardageeye-data.json
```

An empty shelf is a normal state, not an error:

```console
$ python3 yardageeye.py list
No bolts yet - add one with: yardageeye.py add --colorway Kona Sky --yards 3
```

## 3. Price a cut list

```console
$ python3 yardageeye.py cutlist --block 12x12 --grid 2x2 --count 3
Cut list - 12 x 12 in block, 2 x 2 grid, 3 blocks
──────────────────────────────────────────────────────
Finished piece     6.0 x 6.0 in
Cut size           6.5 x 6.5 in  (seam 0.25 in per side)
Pieces per block   4
Total pieces       12
Fabric width       42.0 in  (wof)
Yardage needed     0.34 yd exact - 0.375 yd rounded up to 1/8 yd
Add --check --colorway NAME to compare this cut list against a bolt on hand.
```

`--grid 3x2` means three pieces across and two down; each axis must divide its block side
evenly:

```console
$ python3 yardageeye.py cutlist --block 10x10 --grid 3x3 --count 1
Error: 10 in is not evenly divisible by 3 columns - pick a grid that splits the block evenly (for example --grid 3x3)
```

## 4. Check the shelf before you cut

```console
$ python3 yardageeye.py cutlist --block 12x12 --grid 2x2 --count 3 --check --colorway "Kona Sky"
...
Stock check
──────────────────────────────────────────────────────
Colorway           Kona Sky
On hand            5 yd  (low at 2 yd)
Required           0.34 yd exact
Verdict            OK - 4.66 yd to spare
```

Not enough fabric is exit code `2`, never `1`:

```console
$ python3 yardageeye.py cutlist --block 12x12 --grid 2x2 --count 3 --check --colorway "Kona Snow"
...
Colorway           Kona Snow
On hand            0.2 yd  (low at 2 yd)
Required           0.34 yd exact
Verdict            SHORT - 0.14 yd short
Suggested restock  0.25 yd  (rounded up to 1/8 yd)

$ echo $?
2
```

Use it in a shell conditional:

```bash
if python3 yardageeye.py cutlist --block 12x12 --grid 2x2 --count 3 --check --colorway "Kona Snow" > /dev/null; then
    echo "enough fabric"
elif [ $? -eq 2 ]; then
    echo "order more first"
fi
```

## 5. Cut fabric off a bolt

```console
$ python3 yardageeye.py use --colorway "Kona Sky" --yards 1.5
Used 1.5 yd of Kona Sky - 3.5 yd left
```

Overdrawing and non-positive yardage are refused, and nothing is written:

```console
$ python3 yardageeye.py use --colorway "Kona Sky" --yards 99
Error: cannot use 99 yd of Kona Sky - only 3.5 yd is on hand

$ python3 yardageeye.py use --colorway "Kona Sky" --yards -5
Error: --yards must be greater than 0 (got -5)
```

An unknown colorway points at the fix:

```console
$ python3 yardageeye.py use --colorway "Mystery Linen" --yards 1
Error: --colorway "Mystery Linen" is not stocked - add it first with: yardageeye.py add --colorway "Mystery Linen" --yards 2
```

## 6. Watch the low-yardage flags

```console
$ python3 yardageeye.py low
Restock flags
Colorway       On hand  Low at    Short   Restock
─────────────────────────────────────────────────
Kona Sky        0.5 yd    2 yd   1.5 yd    1.5 yd
Grunge Matcha   0.7 yd  1.5 yd   0.8 yd  0.875 yd
Kona Snow      1.75 yd    2 yd  0.25 yd   0.25 yd
─────────────────────────────────────────────────
3 low bolts - threshold 2 yd - restock suggestions rounded up to 1/8 yd - store: /home/you/yardageeye-data.json
Restock with: yardageeye.py restock --colorway "Kona Sky" --yards 1.5
```

Most urgent first, and every suggestion is rounded **up** to the next 1/8 yard (`0.8` ->
`0.875`). Try a threshold without changing the stored config:

```console
$ python3 yardageeye.py low --low 4
```

## 7. Restock

```console
$ python3 yardageeye.py restock --colorway "Grunge Matcha" --yards 4
Restocked 4 yd of Grunge Matcha - 4.7 yd on hand
```

The `LOW` marker clears as soon as the bolt is back above its threshold.

## 8. Change the defaults

```console
$ python3 yardageeye.py config
Config - store: /home/you/yardageeye-data.json
──────────────────────────────────────────────────────
wof_in       42.0 in  (usable fabric width)
seam_in      0.25 in  (per side)
low_yardage  2.0 yd  (restock threshold)
Set one with: yardageeye.py config --wof 44

$ python3 yardageeye.py config --wof 44 --seam 0.125 --low 3
Config - store: /home/you/yardageeye-data.json
──────────────────────────────────────────────────────
wof_in       44.0 in  (usable fabric width)
seam_in      0.125 in  (per side)
low_yardage  3.0 yd  (restock threshold)
Saved.
```

The next `cutlist` and `low` in a fresh process pick the new values up. Out-of-range values
are refused, echoed back, and never written:

```console
$ python3 yardageeye.py config --wof 0
Error: --wof must be greater than 0 (got 0)
```

## 9. Script it

Every subcommand accepts `--json`; exit codes are unchanged:

```console
$ python3 yardageeye.py low --json
{
  "action": "low",
  "bolt_count": 4,
  "bolts": [
    {
      "colorway": "Grunge Matcha",
      "key": "grunge matcha",
      "shortfall_yards": 0.8000000000000002,
      "suggested_restock_yards": 0.875,
      "threshold": 1.5,
      "yards": 0.7
    }
  ],
  "low_count": 1,
  "store": "/home/you/yardageeye-data.json",
  "threshold_yardage": 2.0
}
```

## 10. Worked example straight from the help

`python3 yardageeye.py cutlist --help` ends with this, and it runs as written:

```bash
python3 yardageeye.py add --colorway "Kona Sky" --yards 3
python3 yardageeye.py cutlist --block 12x12 --grid 2x2 --count 3 --check --colorway "Kona Sky"
```
