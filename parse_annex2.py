"""
Parse ภาคผนวก 2 (hospital pharmacy compounding formulas) from 111371_layout.txt.
Structure:
  - Category: heavily indented (>20 sp), ALL CAPS
  - Formula name: 0 indent, starts capital Latin, not a keyword
  - Ingredient: 6+ sp indent, optional amount at right
  - Meta line: 0 indent, starts "Group :" | "Note :" | "Storage :" | "Synonyms :"
"""
import re, os

EXTRACTED = "111371_layout.txt"
OUT_PATH  = "src/content/docs/annex2.md"

SKIP_RE  = re.compile(r'^เลม\s|^ราชกิจจานุเบกษา|^หนา\s')
PAGE_RE  = re.compile(r'^\s*[๐-๙0-9]+\s*$')
META_KWS = ("Group :", "Note :", "Storage :", "Synonyms :")
CAT_RE   = re.compile(r'^\s{20,}([A-Z][A-Z\s&/]+)\s*$')
NAME_RE  = re.compile(r'^([A-Z][A-Za-z0-9\-\'\(\)\[\]\s\+\.,/%&]+)\n?$')

def load_annex2():
    with open(EXTRACTED, encoding="utf-8") as f:
        all_lines = f.readlines()
    # Start: the real ภาคผนวก 2 section (heavily indented, past line 4900)
    start = next(i for i, ln in enumerate(all_lines) if "ภาคผนวก 2" in ln and i > 4900)
    # End: ภาคผนวก 3
    end = next((i for i, ln in enumerate(all_lines) if "ภาคผนวก 3" in ln and i > start + 10), len(all_lines))
    raw = all_lines[start:end]
    # Remove page headers/footers
    out, skip = [], 0
    for ln in raw:
        s = ln.rstrip()
        stripped = s.strip().lstrip('\x0c')
        if SKIP_RE.match(stripped) or PAGE_RE.match(stripped):
            continue   # skip just this line; content on next line may be important
        out.append(ln.lstrip('\x0c'))   # strip form-feed but keep spaces
    return out

def parse_ingredient(ln):
    """Extract (ingredient_name, amount) from an indented ingredient line."""
    stripped = ln.rstrip()
    content  = stripped.lstrip()
    # Try to split at large gap (≥5 spaces) from right
    m = re.match(r'^(.+?)\s{5,}([\d.,\-]+\s*(?:g|ml|mg|gm|%|L|µg|mcg|mEq|mOsm|mU|unit)?[^\s]*.*?)\s*$', content)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return content.strip(), ""

def parse(lines):
    sections  = []    # [(category_label, [formula_dict])]
    cur_cat   = "สูตรตำรับยาของเภสัชตำรับโรงพยาบาล"
    cur_fmls  = []
    cur_f     = None  # current formula dict

    def save():
        if cur_f and cur_f.get("name"):
            cur_fmls.append(dict(cur_f))

    i = 0
    while i < len(lines):
        ln = lines[i]; s = ln.strip(); i += 1
        if not s: continue

        # ── Section 2 header (สารช่วย) ──────────────────────────────────
        if s.startswith("2. สูตรตำรับของสารช่วย"):
            save(); cur_f = None
            sections.append((cur_cat, cur_fmls[:])); cur_fmls.clear()
            cur_cat = "สูตรตำรับของสารช่วยในเภสัชตำรับโรงพยาบาล"
            continue

        # ── "1. สูตรตำรับยา…" intro line ───────────────────────────────
        if re.match(r'^1\. สูตรตำรับยา', s):
            continue

        # ── Category header ─────────────────────────────────────────────
        m = CAT_RE.match(ln)
        if m:
            cat = m.group(1).strip()
            if len(cat) >= 4:
                save(); cur_f = None
                sections.append((cur_cat, cur_fmls[:])); cur_fmls.clear()
                cur_cat = cat
            continue

        # ── Meta line ───────────────────────────────────────────────────
        kw = next((k for k in META_KWS if s.startswith(k)), None)
        if kw:
            val = s[len(kw):].strip()
            if cur_f is None:
                cur_f = {"name":"?","synonyms":"","ingredients":[],"group":"","note":[],"storage":""}
            key = kw.rstrip(" :")
            if key == "Group":
                cur_f["group"] = val
            elif key == "Note":
                cur_f["note"].append(val)
            elif key == "Storage":
                cur_f["storage"] = val
            elif key == "Synonyms":
                cur_f["synonyms"] = val
            continue

        # ── Ingredient (indented ≥6 spaces) ─────────────────────────────
        indent = len(ln) - len(ln.lstrip())
        if indent >= 6:
            name_part, amt_part = parse_ingredient(ln)
            if cur_f is None:
                cur_f = {"name":"?","synonyms":"","ingredients":[],"group":"","note":[],"storage":""}
            cur_f["ingredients"].append((name_part, amt_part))
            continue

        # ── Formula name (0 indent, starts with capital Latin) ───────────
        if indent == 0 and NAME_RE.match(s) and not any(s.startswith(k) for k in META_KWS):
            save()
            cur_f = {"name": s.strip(), "synonyms":"", "ingredients":[], "group":"", "note":[], "storage":""}
            continue

        # ── Anything else: Thai prose, skip ─────────────────────────────

    save()
    sections.append((cur_cat, cur_fmls[:]))
    return sections

def render_md(sections):
    out = [
        '---',
        'title: "ภาคผนวก 2 — เภสัชตำรับโรงพยาบาล"',
        'description: "ตัวอย่างสูตรตำรับรายการยาเภสัชตำรับโรงพยาบาลและสารช่วย"',
        '---',
        '',
        'ตัวอย่างสูตรตำรับรายการยาเภสัชตำรับโรงพยาบาล (ที่เป็นยาแผนปัจจุบัน) และสารช่วยในเภสัชตำรับโรงพยาบาล',
        '',
        '> **หมายเหตุ** สูตรตำรับต้องมีสารออกฤทธิ์ (active ingredients) อยู่ในระดับการรักษา (therapeutic dose) สำหรับผู้ป่วยเฉพาะราย',
        '',
    ]
    for cat, fmls in sections:
        if not fmls: continue
        out.append(f'\n## {cat}\n')
        for f in fmls:
            if not f["name"] or f["name"] == "?": continue
            out.append(f'\n### {f["name"]}\n')
            if f["synonyms"]:
                out.append(f'*Synonyms: {f["synonyms"]}*\n')
            if f["ingredients"]:
                out.append('| ส่วนประกอบ | ปริมาณ |')
                out.append('|---|:---:|')
                for name_p, amt_p in f["ingredients"]:
                    if name_p:
                        out.append(f'| {name_p} | {amt_p} |')
                out.append('')
            if f["group"]:
                out.append(f'**Group:** {f["group"]}\n')
            if f["storage"]:
                out.append(f'**การเก็บรักษา:** {f["storage"]}\n')
            for note in f.get("note", []):
                if note:
                    out.append(f'> {note}\n')
    return "\n".join(out)

def main():
    os.makedirs("src/content/docs", exist_ok=True)
    raw   = load_annex2()
    sects = parse(raw)
    total = sum(len(fs) for _, fs in sects)
    print(f"Categories: {len(sects)}, Formulas: {total}")
    for cat, fs in sects:
        if fs: print(f"  [{cat}]: {len(fs)}")
    md = render_md(sects)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        fh.write(md)
    print(f"Written {OUT_PATH} ({len(md):,} chars)")

if __name__ == "__main__":
    main()
