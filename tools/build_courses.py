"""Builds courses/<id>.json from course_src/: the shared vocabulary (_shared.json) plus one
language file per course (<id>.json) with that language's words, notes and grammar.

    .venv\\Scripts\\python.exe tools\\build_courses.py            (every language file)
    .venv\\Scripts\\python.exe tools\\build_courses.py zh-CN ja-JP  (just these)

A language file:
    {"id", "language", "tag", "name", "short", "variant"  (texts: {"de": …, "en": …}),
     "natives" (default ["de", "en"] without the course language), "accents", "articles",
     "equivalents", "romanization" (non-Latin scripts: e.g. {"de": "Pinyin", "en": "Pinyin"}),
     "words": {key: "word" | ["script", "romanization"] | {"w": word, "de": …, "en": …} | null},
     "extra": {lesson id: [[word, German, English], …]}   (more words for a shared lesson),
     "notes": {lesson id: [{"de": …, "en": …}, …]},
     "u2" / "u4": {"subtitle": {…}, "lessons": [{"title": {…}, "blocks": [...], "ex": [...]}]},
     "script": {"title": {…}, "subtitle": {…}, "lessons": [...]} or "@name" for a shared one
               (course_src/_script_<name>.json; {lang_de}, {lang_en}, {self}, {self_rom} are filled in)}
"script" is required for every language not written in the Latin alphabet: an introduction to the
writing system that comes before everything else (its own part at the start of the course). Its
lessons are grammar lessons as above, or {"type": "vocab", "title", "notes", "words": [[letter or
[letter, romanization], sound (German), sound (English)], …]} to practise letters like words.
Grammar blocks: {"p" | "h" | "tip": {"de": …, "en": …}}, {"table": [[cell, …], …]} and
{"ex": [[target, {"de": …, "en": …}], …]}; a cell or target may be a plain text, a {"de", "en"} text
or ["script", "romanization"]. Exercises: [question, answer, translation, options or null,
optional instruction], as in a course file. A key set to null leaves that word out on purpose;
a key that's missing is reported.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "course_src"
OUT = ROOT / "courses"
COVERAGE = {"de": "A1 Teile 1–4 – wird erweitert", "en": "A1 parts 1–4 – more coming"}


class BuildError(Exception):
    pass


def text_of(value, native):
    return value[native] if isinstance(value, dict) else value


def convert_blocks(blocks, natives):
    out = {n: [] for n in natives}
    for b in blocks:
        kind, value = next(iter(b.items()))
        for n in natives:
            if kind in ("p", "h", "tip"):
                out[n].append({kind: text_of(value, n)})
            elif kind == "table":
                out[n].append({kind: [[text_of(c, n) for c in row] for row in value]})
            elif kind == "ex":
                out[n].append({kind: [[target, text_of(tr, n)] for target, tr in value]})
            else:
                raise BuildError(f"unknown block {kind!r}")
    return out


def by_natives(value, natives):
    return {n: text_of(value, n) for n in natives} if isinstance(value, dict) else value


def build(src: dict, shared: dict) -> tuple:
    cid = src["id"]
    natives = [n for n in src.get("natives", ["de", "en"]) if n != src["language"]]
    names = {n: src["short"][n] for n in natives}
    words = src.get("words", {})
    known = {w[0] for lesson in shared["lessons"] for w in lesson["words"]}
    unknown = sorted(set(words) - known)
    if unknown:
        raise BuildError(f"{cid}: unknown word keys {unknown}")
    warnings, seen = [], {}

    def row(word, glosses):
        target = word[0] if isinstance(word, list) else word
        if target in seen:
            raise BuildError(f"{cid}: {target!r} twice ({seen[target]} and {glosses['en']})")
        seen[target] = glosses["en"]
        return [word] + [glosses[n].replace("{lang}", names[n]) for n in natives]

    def grammar(lesson_id, g):
        exercises = []
        for ex in g["ex"]:
            q, a, tr, opts = ex[:4]
            if opts and a not in opts:   # the answer must be one of the options, romanization included
                raise BuildError(f"{cid}: answer {a!r} not among the options of {q!r}")
            item = [by_natives(q, natives), by_natives(a, natives), by_natives(tr, natives),
                    [by_natives(o, natives) for o in opts] if opts else None]
            if len(ex) > 4 and ex[4]:
                item.append(by_natives(ex[4], natives))
            exercises.append(item)
        return {"id": lesson_id, "type": "grammar", "title": by_natives(g["title"], natives),
                "explanation": convert_blocks(g["blocks"], natives), "exercises": exercises}

    units = {k: {"id": k, **{f: by_natives(v, natives) for f, v in u.items()}, "lessons": []}
             for k, u in shared["units"].items()}
    for lesson in shared["lessons"]:
        rows = []
        for key, de, en in lesson["words"]:
            if key not in words:
                warnings.append(f"{cid}: no word for {key!r} ({lesson['id']})")
                continue
            value = words[key]
            if value is None:
                continue
            glosses = {"de": de, "en": en}
            if isinstance(value, dict):
                glosses.update({n: value[n] for n in ("de", "en") if n in value})
                value = value["w"]
            if not all(glosses.get(n) for n in natives):
                raise BuildError(f"{cid}: {key!r} needs its own meaning (\"de\" / \"en\")")
            rows.append(row(value, glosses))
        for extra in src.get("extra", {}).get(lesson["id"], []):
            glosses = {"de": extra[1], "en": extra[2]}
            if not all(glosses[n] for n in natives):
                raise BuildError(f"{cid}: extra word {extra[0]!r} in {lesson['id']} lacks a meaning")
            rows.append(row(extra[0], glosses))
        if len(rows) < 4:
            raise BuildError(f"{cid}: lesson {lesson['id']} has only {len(rows)} words")
        out = {"id": lesson["id"], "type": "vocab", "title": by_natives(lesson["title"], natives)}
        notes = src.get("notes", {}).get(lesson["id"])
        if notes:
            out["notes"] = [by_natives(n, natives) for n in notes]
        out["words"] = rows
        units[f"u{lesson['unit']}"]["lessons"].append(out)

    script = src.get("script")
    if isinstance(script, str) and script.startswith("@"):   # a shared introduction: course_src/_script_<name>.json
        self_word = words.get("lang_self")
        self_word, self_rom = (self_word if isinstance(self_word, list) else [self_word, ""])[:2]
        text = (SRC / f"_script_{script[1:]}.json").read_text(encoding="utf-8")
        for key, value in {"lang_de": src["short"].get("de", ""), "lang_en": src["short"].get("en", ""),
                           "self": self_word, "self_rom": self_rom}.items():
            text = text.replace("{" + key + "}", value)
        script = json.loads(text)
    if src.get("romanization") and not script:
        raise BuildError(f"{cid}: a non-Latin script needs an introduction (\"script\")")
    if script:
        units["u0"] = {"id": "u0", "title": by_natives(script["title"], natives),
                       "subtitle": by_natives(script["subtitle"], natives), "lessons": []}
        for i, sl in enumerate(script["lessons"], start=1):
            if sl.get("type") == "vocab":
                out = {"id": f"s{i:02d}", "type": "vocab", "letters": True,
                       "title": by_natives(sl["title"], natives)}
                if sl.get("notes"):
                    out["notes"] = [by_natives(n, natives) for n in sl["notes"]]
                out["words"] = []
                for w in sl["words"]:   # a letter that is also a word (म = I in Nepali): the word wins
                    letter = w[0][0] if isinstance(w[0], list) else w[0]
                    if letter in seen:
                        warnings.append(f"{cid}: letter {letter!r} left out, it's also the word {seen[letter]!r}")
                        continue
                    out["words"].append(row(w[0], {"de": w[1], "en": w[2]}))
            else:
                out = grammar(f"s{i:02d}", sl)
            units["u0"]["lessons"].append(out)

    number = 0
    for unit in ("u2", "u4"):
        part = src.get(unit)
        if not part:
            raise BuildError(f"{cid}: no grammar for {unit}")
        units[unit]["subtitle"] = by_natives(part["subtitle"], natives)
        for g in part["lessons"]:
            number += 1
            units[unit]["lessons"].append(grammar(f"g{number:02d}", g))

    course = {"id": cid, "language": src["language"], "tag": src["tag"]}
    for f in ("name", "short", "variant"):
        course[f] = by_natives(src[f], natives)
    course["level"] = "A1"
    course["coverage"] = by_natives(src.get("coverage", COVERAGE), natives)
    course["natives"] = natives
    if src.get("romanization"):
        course["romanization"] = by_natives(src["romanization"], natives)
    course["accents"] = src.get("accents", "")
    course["articles"] = src.get("articles", [])
    course["equivalents"] = src.get("equivalents", {})
    course["units"] = [units[k] for k in ("u0", "u1", "u2", "u3", "u4") if k in units]
    return course, warnings


def main(ids: list) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    shared = json.loads((SRC / "_shared.json").read_text(encoding="utf-8"))
    files = [SRC / f"{i}.json" for i in ids] if ids else sorted(p for p in SRC.glob("*.json")
                                                              if not p.name.startswith("_"))
    failed = 0
    for path in files:
        try:
            src = json.loads(path.read_text(encoding="utf-8"))
            course, warnings = build(src, shared)
        except (BuildError, KeyError, ValueError, OSError) as e:
            print(f"FAILED {path.name}: {e!r}")
            failed += 1
            continue
        for w in warnings:
            print(f"  note: {w}")
        target = OUT / f"{course['id']}.json"
        target.write_text(json.dumps(course, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        n_words = sum(len(l.get("words", [])) for u in course["units"] for l in u["lessons"])
        n_gram = sum(1 for u in course["units"] for l in u["lessons"] if l["type"] == "grammar")
        print(f"built {target.name}: {n_words} words, {n_gram} grammar lessons")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
