"""
Comprehensive parser for 111371_layout.txt.
Fixes:
  1. Condition/warning body text fully captured (state machine)
  2. 2-column drug rows (name+form merged) handled with fallback regex
Outputs:
  - src/content/docs/drugs/group-*.md   (markdown with full condition text)
  - src/data/search_index.json          (flat list of drugs for search)
  - src/data/drug_counts.json           (counts per group)
"""
import re, os, json

EXTRACTED = "111371_layout.txt"
DOCS_DIR  = "src/content/docs/drugs"
DATA_DIR  = "src/data"

GROUP_META = [
    (1,  "group-1-gi",           "กลุ่มยา 1 — Gastro-intestinal system",                   "ระบบทางเดินอาหาร"),
    (2,  "group-2-cv",           "กลุ่มยา 2 — Cardiovascular system",                      "หัวใจและหลอดเลือด"),
    (3,  "group-3-resp",         "กลุ่มยา 3 — Respiratory system",                         "ทางเดินหายใจ"),
    (4,  "group-4-cns",          "กลุ่มยา 4 — Central nervous system",                     "ระบบประสาทส่วนกลาง"),
    (5,  "group-5-infect",       "กลุ่มยา 5 — Infections",                                 "การติดเชื้อ"),
    (6,  "group-6-endo",         "กลุ่มยา 6 — Endocrine system",                           "ต่อมไร้ท่อ"),
    (7,  "group-7-obgyn",        "กลุ่มยา 7 — Obstetrics, Gynaecology and Urinary-tract",  "สูติกรรมและนรีเวช"),
    (8,  "group-8-onco",         "กลุ่มยา 8 — Malignant disease and Immunosuppression",    "มะเร็งวิทยา"),
    (9,  "group-9-nutrition",    "กลุ่มยา 9 — Nutrition and blood",                        "โภชนาการและเลือด"),
    (10, "group-10-msk",         "กลุ่มยา 10 — Musculoskeletal and joint diseases",         "กล้ามเนื้อและข้อ"),
    (11, "group-11-eye",         "กลุ่มยา 11 — Eye",                                       "ดวงตา"),
    (12, "group-12-ent",         "กลุ่มยา 12 — Ear, nose, oropharynx and oral cavity",     "หู จมูก ช่องปาก"),
    (13, "group-13-skin",        "กลุ่มยา 13 — Skin",                                      "ผิวหนัง"),
    (14, "group-14-vaccines",    "กลุ่มยา 14 — Immunological products and vaccines",       "วัคซีนและผลิตภัณฑ์ภูมิคุ้มกัน"),
    (15, "group-15-anaesthesia", "กลุ่มยา 15 — Anaesthesia",                               "ยาสลบ"),
    (16, "group-16-poison",      "กลุ่มยา 16 — Drugs used in poisoning and toxicology",    "พิษวิทยา"),
    (17, "group-17-contrast",    "กลุ่มยา 17 — Contrast media and Radiopharmaceuticals",   "สารทึบรังสี"),
]

# ── Regex ───────────────────────────────────────────────────────────────────
GROUP_HEAD  = re.compile(r'^กลุ่มยา\s+(\d+)\s+')
SUB_HEAD    = re.compile(r'^\s*(\d+\.\d+(?:\.\d+)?)\s+(.+)')
ACC_TYPES   = r'(b|s|ex|R1|R2)'
# 3-column: "N.  drug name    dosage form    acc"  (period after number optional)
DRUG_3COL   = re.compile(r'^\s{0,4}(\d+)\.?\s+(.+?)\s{3,}(.+?)\s{3,}' + ACC_TYPES + r'\s*$')
# 2-column fallback: "N.  drug name+form         acc"  (large gap ≥10 spaces)
DRUG_2COL   = re.compile(r'^\s{0,4}(\d+)\.?\s+(.+?)\s{10,}' + ACC_TYPES + r'\s*$')
# Continuation with its own account: "               form    acc"
CONT_ACC    = re.compile(r'^\s{8,}(.+?)\s{3,}' + ACC_TYPES + r'\s*$')
PAGE_RE     = re.compile(r'^\s*[๐-๙0-9]+\s*$')
SKIP_RE     = re.compile(r'^เลม\s|^ราชกิจจานุเบกษา|^หนา\s')
NOTE_KW     = ("เงื่อนไข", "คำเตือนและข้อควรระวัง", "คำแนะนำ", "หมายเหตุ",
               "ยากำพร้า", "วัตถุที่ออกฤทธิ์", "ยาเสพติด")
# Known dosage-form suffixes to help split 2-col rows
FORM_WORDS  = re.compile(
    r'\s+(tab|cap|inj|sol|susp|syr|oint|cream|patch|supp|spray|drop|pwdr|mixt|'
    r'sterile sol|sterile pwdr|oral sol|aqueous sol|DPI|MDI|SR tab|EC tab|SR cap|EC cap|'
    r'film coated tab|chewable tab|orodispersible tab|sublingual tab|compressed tab|'
    r'transdermal|inhalation sol|spirit|elixir|gel|lotion|foam|strip|implant|'
    r'pessary|enema|granules|pellets|lozenge|troche|buccal tab)'
    r'[\s,()เ-๙]*$', re.IGNORECASE)

def load_lines():
    with open(EXTRACTED, encoding="utf-8") as f:
        return f.readlines()

def find_content_boundaries(lines):
    occ = {}
    for i, ln in enumerate(lines):
        m = GROUP_HEAD.match(ln.strip())
        if m:
            occ.setdefault(int(m.group(1)), []).append(i)
    return {n: ids[1] if len(ids) > 1 else ids[0] for n, ids in occ.items()}

def clean(lines):
    out, skip = [], 0
    for ln in lines:
        s = ln.rstrip()
        if SKIP_RE.match(s.strip()) or PAGE_RE.match(s.strip()):
            skip = 2; continue
        if skip > 0:
            skip -= 1; continue
        out.append(s)
    return out

def split_2col_name_form(text):
    """Try to split 'drug name tab' into ('drug name', 'tab')."""
    m = FORM_WORDS.search(text)
    if m:
        return text[:m.start()].strip(), text[m.start():].strip()
    return text.strip(), ""

# ── State-machine tokeniser ──────────────────────────────────────────────────
def tokenise(lines):
    """
    States: DRUG (after a drug row) | NOTE (inside a condition/warning block) | NEUTRAL
    Tokens: subhead | drug | note_kw | note_body | prose
    """
    STATE_NEUTRAL = 0
    STATE_DRUG    = 1
    STATE_NOTE    = 2

    state = STATE_NEUTRAL
    last_drug = None

    for line in lines:
        s = line.strip()
        if not s:
            continue

        # ── Sub-section heading ────────────────────────────────────────────
        m = SUB_HEAD.match(s)
        if m:
            state = STATE_NEUTRAL
            last_drug = None
            yield ('subhead', m.group(1), m.group(2))
            continue

        # ── Drug row (3-column) ───────────────────────────────────────────
        m = DRUG_3COL.match(line)
        if m and m.group(3).strip():   # guard: dosage form must not be blank
            num, name, form, acc = m.group(1), m.group(2).strip(), m.group(3).strip(), m.group(4).strip()
            last_drug = [num, name, form, acc]
            state = STATE_DRUG
            yield ('drug', num, name, form, acc)
            continue

        # ── Drug row (2-column fallback) ──────────────────────────────────
        m = DRUG_2COL.match(line)
        if m:
            combined, acc = m.group(2).strip(), m.group(3).strip()
            name, form = split_2col_name_form(combined)
            last_drug = [m.group(1), name, form, acc]
            state = STATE_DRUG
            yield ('drug', m.group(1), name, form, acc)
            continue

        # ── Continuation with its own account type ────────────────────────
        m = CONT_ACC.match(line)
        if m and state == STATE_DRUG and last_drug:
            extra_form, extra_acc = m.group(1).strip(), m.group(2).strip()
            yield ('drug_extra', extra_form, extra_acc)
            continue

        # ── Dosage form continuation (wraps to next line, no account type)
        if state == STATE_DRUG and last_drug and line.startswith(' ' * 8):
            last_drug[2] = (last_drug[2] + ', ' + s).strip(', ')
            continue  # absorbed silently

        # ── Note / condition keyword ──────────────────────────────────────
        if any(s.startswith(kw) for kw in NOTE_KW):
            state = STATE_NOTE
            last_drug = None
            yield ('note_kw', s)
            continue

        # ── Inside a note block ───────────────────────────────────────────
        if state == STATE_NOTE:
            yield ('note_body', s)
            continue

        # ── Prose (outside note, outside drug continuation) ───────────────
        state = STATE_NEUTRAL
        last_drug = None
        yield ('prose', s)

# ── Renderer ─────────────────────────────────────────────────────────────────
def render(tokens, group_slug, search_accumulator, subsection_label=""):
    """Return markdown body and fill search_accumulator with drug entries."""
    out = []
    drug_table = []      # buffered rows for current subsection table
    note_lines = []      # buffered note block lines
    cur_sub = subsection_label
    last_drug_entry = None   # for attaching conditions to search index

    def flush_table():
        if drug_table:
            out.append("")
            out.append("| # | ยา | รูปแบบยา | บัญชี |")
            out.append("|---|---|---|:---:|")
            for row in drug_table:
                out.append(row)
            out.append("")
            drug_table.clear()

    def flush_notes():
        if note_lines:
            out.append("")
            for ln in note_lines:
                out.append(ln)
            out.append("")
            note_lines.clear()

    for tok in tokens:
        kind = tok[0]

        if kind == 'subhead':
            flush_table()
            flush_notes()
            cur_sub = f"{tok[1]} {tok[2]}"
            out.append(f"\n### {cur_sub}\n")

        elif kind == 'drug':
            flush_notes()
            _, num, name, form, acc = tok
            row = f"| {num} | {name} | {form} | **{acc}** |"
            drug_table.append(row)
            last_drug_entry = {
                "name": name, "form": form, "account": acc,
                "group": group_slug, "section": cur_sub, "conditions": ""
            }
            search_accumulator.append(last_drug_entry)

        elif kind == 'drug_extra':
            _, extra_form, extra_acc = tok
            if drug_table:
                drug_table.append(f"|  | | {extra_form} | **{extra_acc}** |")
            search_accumulator.append({
                "name": last_drug_entry["name"] if last_drug_entry else "",
                "form": extra_form, "account": extra_acc,
                "group": group_slug, "section": cur_sub, "conditions": ""
            })

        elif kind == 'note_kw':
            flush_table()
            label = tok[1]
            note_lines.append(f"> **{label}**")

        elif kind == 'note_body':
            body_line = tok[1]
            note_lines.append(f"> {body_line}")
            # Attach condition text to the most recent search entry
            if last_drug_entry is not None:
                last_drug_entry["conditions"] = (
                    last_drug_entry["conditions"] + " " + body_line
                ).strip()

        elif kind == 'prose':
            if note_lines:
                note_lines.append(f"> {tok[1]}")
            else:
                flush_table()
                out.append(tok[1])

    flush_table()
    flush_notes()
    return "\n".join(out)

# ── Main ─────────────────────────────────────────────────────────────────────
def main():
    os.makedirs(DOCS_DIR, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    lines = load_lines()
    bounds = find_content_boundaries(lines)

    # Find where ภาคผนวก 2 starts to cap group 17
    annex2 = next(
        (i for i, ln in enumerate(lines) if "ภาคผนวก 2" in ln and i > bounds.get(17, 0)),
        len(lines)
    )
    sorted_groups = sorted(bounds)
    bounds_end = {}
    for idx, n in enumerate(sorted_groups):
        nxt = bounds[sorted_groups[idx + 1]] if idx + 1 < len(sorted_groups) else annex2
        bounds_end[n] = nxt

    all_search = []
    counts_out = []
    totals = {"b": 0, "s": 0, "ex": 0, "R1": 0, "R2": 0}

    for num, slug, title, th in GROUP_META:
        if num not in bounds:
            print(f"  skip {num}")
            continue

        raw     = lines[bounds[num]:bounds_end[num]]
        cleaned = clean(raw)
        tokens  = list(tokenise(cleaned))

        group_search = []
        body = render(tokens, slug, group_search)

        # Write markdown
        path = os.path.join(DOCS_DIR, f"{slug}.md")
        fm   = f'---\ntitle: "{title}"\ndescription: "{th} — บัญชียาหลักแห่งชาติ พ.ศ. 2569"\n---\n\n'
        with open(path, "w", encoding="utf-8") as f:
            f.write(fm + body)

        # Count by account type
        c = {"b": 0, "s": 0, "ex": 0, "R1": 0, "R2": 0}
        for e in group_search:
            acc = e["account"]
            if acc in c:
                c[acc] += 1
                totals[acc] += 1

        total = sum(c.values())
        counts_out.append({"num": num, "slug": slug, "en": title, "th": th,
                            "counts": c, "total": total})
        all_search.extend(group_search)
        print(f"  {slug}: {total} drugs  (b:{c['b']} s:{c['s']} ex:{c['ex']} R1:{c['R1']} R2:{c['R2']})")

    # Save drug counts
    with open(f"{DATA_DIR}/drug_counts.json", "w", encoding="utf-8") as f:
        json.dump({"groups": counts_out, "totals": totals}, f, ensure_ascii=False, indent=2)

    # Save search index (name, form, account, group slug, section, conditions)
    with open(f"{DATA_DIR}/search_index.json", "w", encoding="utf-8") as f:
        json.dump(all_search, f, ensure_ascii=False)

    grand = sum(totals.values())
    print(f"\nTotal: {grand}  {totals}")
    print(f"Search index: {len(all_search)} entries")

if __name__ == "__main__":
    main()
