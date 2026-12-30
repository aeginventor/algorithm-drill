#!/usr/bin/env python3
"""백준허브가 올린 커밋을 처음부터 따라가며 풀이 기록을 만든다.

백준허브는 제출할 때마다 문제 폴더의 README.md 를 덮어쓴다. 그래서 지금 파일만 보면 마지막 제출밖에 알 수 없다.
이 스크립트는 지난 커밋에서 제출을 하나씩 찾아
  1. 문제 폴더의 README.md 에 '내 기록' 표를 넣고 (언어와 날짜를 나란히 비교)
  2. '기록.md' 에 다시 풀 문제와 주마다 푼 문제를 적고
  3. 유형별 목차(type_index.py)에 결과와 한 줄을 더한다.
따로 저장하는 파일은 없다. 모두 커밋 기록에서 다시 만드므로 지워도 되살아난다.

코드 첫 줄의 주석에 결과와 걸린 시간을 적으면 함께 읽는다. 뒤의 글은 없어도 된다.
    # △ 35분 딱 나누어떨어질 때도 1을 더해야 하는지 헷갈렸다
    // O 22분

실행: python3 .github/scripts/records.py [저장소 폴더]
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import NamedTuple
from urllib.parse import quote

sys.dont_write_bytecode = True  # __pycache__ 폴더가 저장소에 올라가지 않게 한다

import type_index  # noqa: E402
from type_index import LANGUAGES, NO_TYPE, PAGE_MARK, escape, link_to, parse_problem, read_section, table  # noqa: E402

KEEP_STATEMENT = False  # True 로 바꾸면 README.md 에 백준 문제 본문을 남긴다
RECORDS = "기록.md"
OPEN, CLOSE = "<!-- 내 기록 시작: 자동으로 다시 쓰는 부분 -->", "<!-- 내 기록 끝 -->"

KOREA = timezone(timedelta(hours=9))
DAY_STARTS = timedelta(hours=6)  # solved.ac 의 하루는 오전 6시에 바뀐다
LATE = timedelta(days=3)  # 이보다 늦게 올라온 제출은 예전 코드로 보고 주간 기록에서 뺀다
RECENT = timedelta(weeks=2)  # '다시 풀 것' 에서 이보다 오래된 문제는 접어 둔다
WEEKDAYS = "월화수목금토일"
NBSP = "\N{NO-BREAK SPACE}"  # 표의 좁은 칸에서 '△ 35분' 이 두 줄로 나뉘지 않게 한다

MARKS = {"O": "Oo○◯⭕ㅇ", "△": "△▲^", "X": "Xx×✕❌"}
MARK = "|".join(["세모", *(f"[{re.escape(letters)}]" for letters in MARKS.values())])
HEADER = re.compile(
    rf"\s*(?:#|//|--|/\*+|\*)\s*(?:결과\s*:?\s*)?(?P<mark>{MARK})"
    r"(?P<time>\s*\(?(?:(?P<hours>\d+)\s*시간\s*)?(?:(?P<minutes>\d+)\s*분)?\)?)(?P<rest>.*)"
)


class Note(NamedTuple):
    mark: str = ""  # 'O', '△', 'X', 안 적었으면 ''
    minutes: int = 0  # 걸린 시간, 안 적었으면 0
    text: str = ""

    def __str__(self) -> str:
        return f"{self.mark}{NBSP}{self.minutes}분" if self.minutes else self.mark


@dataclass
class Solve:
    at: datetime  # 제출한 때
    language: str  # 'Python': 같은 언어인지 볼 때 쓴다
    version: str  # 'PyPy3': 표에 적는다
    speed: str  # '106 ms'
    memory: str  # '14652 KB'
    path: str  # 저장소 안의 코드 위치
    blob: str  # 코드 내용의 번호. 지금 파일과 다르면 그 뒤에 덮어쓴 것이다
    commit: str
    note: Note
    late: bool  # 예전에 낸 코드가 뒤늦게 올라왔는가

    @property
    def day(self) -> date:
        return (self.at - DAY_STARTS).date()


class Change(NamedTuple):
    old: str  # 바뀌기 전 내용의 번호. 새 파일이면 0뿐이다
    new: str  # 바뀐 뒤 내용의 번호. 지운 파일이면 0뿐이다
    path: str


# ── 읽기 ──────────────────────────────────────────────────────────────


def read_solves(root: Path) -> tuple[dict[tuple[str, str], list[Solve]], dict[tuple[str, str], type_index.Problem]]:
    """{(사이트, 문제 번호): 푼 순서대로 나열한 풀이} 와 {(사이트, 문제 번호): 유형이 적혀 있던 마지막 README.md}"""
    solves: dict[tuple[str, str], list[Solve]] = defaultdict(list)
    typed: dict[tuple[str, str], type_index.Problem] = {}
    files: dict[str, str] = {}  # 그 커밋까지 쌓인 파일: {위치: 내용의 번호}
    with Blobs(root) as blobs:
        for commit, when, changes in read_commits(root):
            for change in changes:
                files[change.path] = change.new
            changed = {change.path for change in changes}
            moved = {change.old: change.path for change in changes if not change.new.strip("0")}
            for change in changes:
                path = PurePosixPath(change.path)
                if not change.new.strip("0") or path.parts[0].startswith(".") or not type_index.is_code(path.name):
                    continue
                readme = f"{path.parent}/README.md"
                problem = parse_problem(blobs.read(files[readme])) if files.get(readme, "").strip("0") else None
                if problem is None:
                    continue
                if problem.types != [NO_TYPE]:
                    typed[problem.site, problem.number] = problem
                known = solves[problem.site, problem.number]
                if change.new in moved:  # 난이도가 바뀌어 폴더를 옮긴 것
                    for solve in known:
                        solve.path = change.path if solve.path == moved[change.new] else solve.path
                    continue
                by_hand = readme not in changed  # 백준허브는 코드와 README.md 를 늘 함께 올린다
                solve = read_solve(blobs, change, "" if by_hand else files[readme], commit, when)
                if by_hand:
                    same = [s for s in known if s.path == change.path]
                else:  # 채점 현황을 다시 열면 같은 제출이 또 올라올 수 있다
                    same = [s for s in known if (s.at, s.language) == (solve.at, solve.language)]
                if not same:
                    known.append(solve)
                elif by_hand or same[-1].path == change.path:
                    same[-1].blob, same[-1].commit = solve.blob, solve.commit
                    if solve.note.mark and (by_hand or not same[-1].note.mark):
                        same[-1].note = solve.note
    return {key: merge_days(sorted(known, key=lambda s: s.at)) for key, known in solves.items()}, typed


def read_solve(blobs: Blobs, change: Change, readme: str, commit: str, when: datetime) -> Solve:
    """코드와 그때의 README.md 에서 풀이 하나를 읽는다. 손으로 올려서 README.md 가 없으면 커밋한 때를 푼 때로 본다."""
    text = blobs.read(readme) if readme else ""
    speed = re.match(r"메모리: (.+?), 시간: (.+?)(?:, 언어: (.+))?$", read_section(text, "성능 요약"))
    memory, time, version = speed.groups() if speed else ("", "", None)
    numbers = re.findall(r"\d+", read_section(text, "제출 일자"))
    at = datetime(*map(int, numbers[:6]), tzinfo=KOREA) if len(numbers) >= 5 else when
    language = type_index.language(Path(change.path))
    return Solve(
        at=at,
        language=language,
        version=version or language,
        speed=time,
        memory=memory,
        path=change.path,
        blob=change.new,
        commit=commit,
        note=read_note(blobs.read(change.new)),
        late=when - at > LATE,
    )


def merge_days(solves: list[Solve]) -> list[Solve]:
    """같은 날 같은 언어로 여러 번 낸 것은 한 번으로 본다. 마지막 제출을 남긴다."""
    days: dict[tuple[date, str], Solve] = {}
    for solve in solves:
        before = days.pop((solve.day, solve.language), None)
        if before and not solve.note.mark:
            solve.note = before.note
        days[solve.day, solve.language] = solve
    return list(days.values())


def read_note(code: str) -> Note:
    """코드 앞부분의 주석에서 결과를 찾는다. 'O(N)' 이나 'x 좌표' 같은 보통 주석은 결과가 아니다."""
    lines = [line for line in code.splitlines() if line.strip()]
    for number, line in enumerate(lines[:10]):
        found = HEADER.match(line)
        if found is None:
            continue
        timed = found["hours"] or found["minutes"]
        plain = number == 0 and not found["mark"].islower() and re.match(r"\s|$", found["time"] + found["rest"])
        if timed or plain:
            mark = next((mark for mark, letters in MARKS.items() if found["mark"] in letters), "△")
            text = found["rest"].strip().removesuffix("*/").strip(" \t,:·|-")
            return Note(mark, int(found["hours"] or 0) * 60 + int(found["minutes"] or 0), text)
    return Note()


def read_commits(root: Path) -> Iterator[tuple[str, datetime, list[Change]]]:
    """첫 커밋부터 (번호, 커밋한 때, 바뀐 파일들)."""
    log = git(root, "log", "--reverse", "--first-parent", "-m", "--raw", "--no-renames", "--no-abbrev", "-z",
              "--format=%x01%H%x00%at")  # fmt: skip
    for entry in log.split("\x01")[1:]:
        commit, when, *fields = entry.split("\0")
        changes = [
            Change(*head.split()[2:4], path) for head, path in zip(fields[::2], fields[1::2]) if ":" in head
        ]
        yield commit, datetime.fromtimestamp(int(when), KOREA), changes


class Blobs:
    """내용의 번호로 지난 파일을 읽는다."""

    def __init__(self, root: Path) -> None:
        self.process = subprocess.Popen(
            ["git", "-C", str(root), "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
        )

    def read(self, blob: str) -> str:
        self.process.stdin.write(f"{blob}\n".encode())
        self.process.stdin.flush()
        size = int(self.process.stdout.readline().split()[2])
        return self.process.stdout.read(size + 1)[:size].decode("utf-8", errors="replace").replace("\r\n", "\n")

    def __enter__(self) -> Blobs:
        return self

    def __exit__(self, *_: object) -> None:
        self.process.communicate()


def git(root: Path, *arguments: str) -> str:
    done = subprocess.run(["git", "-C", str(root), *arguments], check=True, capture_output=True)
    return done.stdout.decode("utf-8", errors="replace")


# ── 쓰기 ──────────────────────────────────────────────────────────────


class Links:
    """코드로 가는 주소. 덮어써서 지금 파일에 없는 코드는 그때의 커밋으로 보낸다."""

    def __init__(self, root: Path) -> None:
        self.root = root
        entries = git(root, "ls-tree", "-r", "-z", "HEAD").split("\0")
        self.files = {path: head.split()[2] for head, _, path in (e.partition("\t") for e in entries) if path}
        name = os.environ.get("GITHUB_REPOSITORY")  # Actions 안에서는 '주인/저장소' 가 들어 있다
        name = name or re.sub(r".*github\.com[:/]|\.git\s*$", "", git(root, "remote", "get-url", "origin")).strip()
        self.site = f"https://github.com/{name}"

    def exists(self, solve: Solve) -> bool:
        return self.files.get(solve.path) == solve.blob

    def to(self, solve: Solve, page: Path) -> str:
        if self.exists(solve):
            return link_to(self.root / solve.path, page)
        return f"<{self.site}/blob/{solve.commit}/{quote(solve.path)}>"


def problem_readme(text: str, page: Path, solves: list[Solve], links: Links) -> str:
    """문제 폴더의 README.md 에 '내 기록' 표를 넣는다."""
    text = re.sub(rf"{re.escape(OPEN)}.*?{re.escape(CLOSE)}\n\n", "", text, flags=re.DOTALL)
    if not KEEP_STATEMENT:
        text = re.sub(r"\n### 문제 설명\b.*", "", text, flags=re.DOTALL).rstrip() + "\n"
    rows = [
        [f"{s.at - DAY_STARTS:%Y-%m-%d}", f"[{escape(s.version)}]({links.to(s, page)})",
         "예전 코드" if s.late else s.note, s.speed, s.memory, escape(s.note.text)]
        for s in solves
    ]  # fmt: skip
    header = ["푼 날", "코드", "결과", "실행 시간", "메모리", "한 줄"]
    block = [OPEN, "### 내 기록", "", *table(header, ["---", "---", "---", "---:", "---:", "---"], rows), CLOSE, "", ""]
    head = re.search(r"^\[문제 링크\].*\n\n?", text, re.MULTILINE)
    return text[: head.end()].rstrip() + "\n\n" + "\n".join(block) + text[head.end() :].lstrip()


def records_page(root: Path, solved: list[tuple[type_index.Problem, list[Solve]]]) -> str:
    """'기록.md': 다시 풀 문제와 주마다 푼 문제."""
    page = root / RECORDS

    def name(problem: type_index.Problem) -> str:  # 문제 폴더로 가는 이름
        folder = problem.codes[0].parent if problem.codes else page.parent
        return f"[{problem.number} {escape(problem.title)}]({link_to(folder, page)})"

    def unfinished_table(pairs: list[tuple[type_index.Problem, Solve]]) -> list[str]:
        rows = [[name(p), s.language, s.note, f"{s.day:%-m/%-d}", escape(s.note.text)] for p, s in pairs]
        return table(["문제", "언어", "결과", "푼 날", "한 줄"], ["---"] * 5, rows)

    again = [(problem, solve) for problem, solves in solved if (solve := unfinished(solves))]
    again.sort(key=lambda pair: (pair[1].note.mark != "X", -pair[1].at.timestamp()))  # X 먼저, 그다음 요즘 것부터
    weeks: dict[date, list[tuple[Solve, type_index.Problem]]] = defaultdict(list)
    for problem, solves in solved:
        for solve in solves:
            if not solve.late:
                weeks[solve.day - timedelta(days=solve.day.weekday())].append((solve, problem))
    lines = [
        f"{PAGE_MARK}입니다. 고쳐도 새 풀이가 올라오면 다시 써집니다. -->",
        "",
        "# 풀이 기록",
        "",
        f"[← 유형별 목차]({link_to(root / 'README.md', page, '#' + type_index.anchor('유형별 목차'))}) · "
        f"[다시 풀 것 {len(again)}개](#다시-풀-것)",
        "",
        "O는 30분 안에 혼자 푼 것이고, △는 힌트를 봤거나 30분을 넘긴 것입니다. 하루는 오전 6시에 바뀝니다.",
        "",
        "## 다시 풀 것",
        "",
    ]
    if again:
        lines += ["마지막 결과가 △나 X인 문제입니다. 다시 풀어 O가 되면 저절로 빠집니다."]
        lines += ["Python으로 푼 문제는 Python 결과만 봅니다.", ""]
        last = max(solve.day for _, solves in solved for solve in solves)
        old = [pair for pair in again if last - pair[1].day >= RECENT]
        recent = [pair for pair in again if last - pair[1].day < RECENT]
        if recent:
            lines += unfinished_table(recent)
        if old:
            lines += ["<details>", f"<summary>2주가 지난 것 {len(old)}개</summary>", ""]
            lines += [*unfinished_table(old), "</details>", ""]
    else:
        lines += ["지금은 없습니다.", ""]
    for monday in sorted(weeks, reverse=True):
        week = sorted(weeks[monday], key=lambda pair: pair[0].at)
        counts = Counter(solve.note.mark for solve, _ in week)
        results = [f"{mark} {counts[mark]}개" for mark in MARKS if counts[mark]]
        lines += [f"## {korean(monday)} ~ {korean(monday + timedelta(days=6))}", ""]
        lines += [" · ".join([f"{len(week)}번 풀었습니다", *results]), ""]
        rows = [
            [f"{s.day:%-m/%-d}{NBSP}{WEEKDAYS[s.day.weekday()]}", name(p), s.language, s.note, escape(s.note.text)]
            for s, p in week
        ]
        lines += table(["날짜", "문제", "언어", "결과", "한 줄"], ["---"] * 5, rows)
        if any(counts[mark] for mark in MARKS):
            lines += ["<details>", "<summary>블로그에 붙여 넣을 글</summary>", ""]
            lines += ["```text", *blog_text(week), "```", "", "</details>", ""]
    return "\n".join(lines)


def summary(root: Path, solved: list[tuple[type_index.Problem, list[Solve]]]) -> str:
    """첫 화면 맨 위에 적을 한 줄: 언어마다 몇 문제를 풀었고, 다시 풀 것이 몇 개인지."""
    languages = Counter(name for problem, _ in solved for name in {type_index.language(c) for c in problem.codes})
    parts = [
        f"**[풀이 기록]({link_to(root / RECORDS, root / 'README.md')})**",
        f"{len(solved)}문제",
        *(f"{name} {languages[name]}" for name in dict.fromkeys(LANGUAGES.values()) if languages[name]),
        f"다시 풀 것 {sum(bool(unfinished(solves)) for _, solves in solved)}개",
    ]
    return " · ".join(parts)


def blog_text(week: list[tuple[Solve, type_index.Problem]]) -> list[str]:
    """티스토리 주간 글에 그대로 붙일 수 있는 글. 결과를 적은 풀이만 넣는다."""
    days: dict[date, list[str]] = defaultdict(list)
    for solve, problem in week:
        if solve.note.mark:
            language = "" if solve.language == "Python" else f" ({solve.language})"
            text = f"{problem.number} {problem.title}{language}  {solve.note.mark}  {solve.note.text}".rstrip()
            days[solve.day].append(text.replace("```", ""))
    blocks = [[f"{korean(day)} ({WEEKDAYS[day.weekday()]})", *texts, ""] for day, texts in days.items()]
    return [line for block in blocks for line in block][:-1]


def korean(day: date) -> str:
    return f"{day.month}월 {day.day}일"


def unfinished(solves: list[Solve]) -> Solve | None:
    """결과를 적은 마지막 풀이가 O 가 아니면 그 풀이.

    Python 으로 푼 적이 있으면 Python 만 본다. Java 와 C++ 는 아는 풀이를 옮겨 쓰는 연습이기 때문이다.
    """
    marked = [solve for solve in solves if solve.note.mark]
    marked = [solve for solve in marked if solve.language == "Python"] or marked
    return marked[-1] if marked and marked[-1].note.mark != "O" else None


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    links = Links(root)
    records, typed = read_solves(root)
    problems = type_index.read_problems(root, typed)
    solved = [(problem, records.get((problem.site, problem.number), [])) for problem in problems]
    for problem, solves in solved:
        problem.again = bool(unfinished(solves))
        problem.marks = {root / s.path: s.note.mark for s in solves if links.exists(s)}
        problem.notes = [
            f"{escape(problem.number)} {escape(problem.title)} ({s.language}) {s.note.mark} {escape(s.note.text)}"
            for s in solves
            if s.note.text
        ]
        for page in {code.parent / "README.md" for code in problem.codes}:
            text = page.read_text(encoding="utf-8")
            page.write_bytes(problem_readme(text, page, solves, links).encode("utf-8"))

    index, pages = type_index.build(root, problems, summary(root, solved))
    pages[root / RECORDS] = records_page(root, solved)
    type_index.write(root, index, pages)
    print(f"문제 {len(problems)}개, 풀이 {sum(len(solves) for _, solves in solved)}번을 기록했습니다.")


if __name__ == "__main__":
    main()
