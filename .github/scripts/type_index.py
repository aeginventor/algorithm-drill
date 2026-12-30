#!/usr/bin/env python3
"""백준허브가 올린 풀이를 유형별로 모아 목차를 만든다.

문제 폴더의 README.md 에서 유형(백준은 '### 분류', 프로그래머스는 '### 구분')을 읽어
  1. 저장소 첫 화면 README.md 의 목차 표시 줄 사이에 유형별 문제 수를 쓰고
  2. 유형마다 '유형별/<사이트>/<유형>.md' 에 문제 목록을 쓴다.

폴더 이름이 아니라 README.md 의 내용을 읽으므로, 백준허브의 저장 경로를 바꿔도 그대로 동작한다.

실행: python3 .github/scripts/type_index.py [저장소 폴더]
"""
from __future__ import annotations

import os
import re
import sys
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote, urlsplit

PAGES = "유형별"  # 유형 문서를 두는 폴더
PAGE_MARK = "<!-- 자동으로 만든 문서"  # 이 글로 시작하는 문서만 지우거나 다시 쓴다
NOTES = "한 줄 모음"  # 유형 문서 끝에 모은 한 줄의 제목
START, END = "<!-- 유형별 목차 시작", "<!-- 유형별 목차 끝 -->"

SITES = {
    "acmicpc.net": "백준",
    "school.programmers.co.kr": "프로그래머스",
    "swexpertacademy.com": "SWEA",
    "jungol.co.kr": "정올",
    "doj.kr": "DOJ",
    "leetcode.com": "LeetCode",
    "codeforces.com": "Codeforces",
}

# 백준 유형을 목차에 적는 순서. 괄호 안은 흔히 쓰는 다른 이름이다.
# 여기에 없는 유형은 '그 밖의 유형'에 들어간다. 옮기려면 원하는 줄에 이름을 더하면 된다.
GROUPS = {
    "구현·문자열·정렬": "구현, 시뮬레이션, 많은 조건 분기, 재귀, 문자열, 파싱, 정규 표현식, kmp, 정렬",
    "완전 탐색": "브루트포싱, 백트래킹, 비트마스킹, 중간에서 만나기",
    "그래프·트리": "그래프, 그래프 탐색, 너비 우선 탐색 (BFS), 깊이 우선 탐색 (DFS), 격자 그래프, 플러드 필, "
    "0-1 너비 우선 탐색, 최단 경로, 데이크스트라 (다익스트라), 벨만–포드, 플로이드–워셜, 최소 스패닝 트리 (MST), "
    "방향 비순환 그래프 (DAG), 위상 정렬, 이분 그래프, 함수형 그래프, 강한 연결 요소, 트리, 최소 공통 조상 (LCA)",
    "다이나믹 프로그래밍": "다이나믹 프로그래밍 (DP), 배낭 문제, 가장 긴 증가하는 부분 수열 문제 (LIS), "
    "최장 공통 부분 수열 문제 (LCS), 트리dp, 비트필드를 이용한 dp, "
    "외판원 순회 문제, 역추적",
    "이분 탐색·두 포인터·누적 합": "이분 탐색, 매개 변수 탐색 (파라메트릭 서치), 두 포인터, 슬라이딩 윈도우, 누적 합, "
    "차분 배열 트릭, 스위핑, 값 및 좌표 압축",
    "자료 구조": "자료 구조, 스택, 큐, 덱, 우선순위 큐 (힙), 집합과 맵, 해시를 사용한 집합과 맵, 트리를 사용한 집합과 맵, "
    "해싱, 연결 리스트, 분리 집합 (유니온 파인드), 트라이, 희소 배열, 세그먼트 트리, 느리게 갱신되는 세그먼트 트리",
    "그리디·분할 정복": "그리디, 분할 정복, 분할 정복을 이용한 거듭제곱, 해 구성하기, 애드 혹, 런타임 전의 전처리",
    "수학": "수학, 사칙연산, 정수론, 홀짝성, 소수 판정, 에라토스테네스의 체, 유클리드 호제법, 조합론, 포함 배제의 원리, "
    "확률론, 비둘기집 원리, 모듈로 곱셈 역원, 페르마의 소정리, 피사노 주기, 선형대수학, 미적분학, 게임 이론, "
    "임의 정밀도 및 큰 수 연산, 기하학, 피타고라스 정리, 선분 교차 판정, 다각형의 넓이, 볼록 껍질",
}
NO_TYPE = "유형 정보 없음"

# 백준이 이름을 바꾼 유형. 예전 이름으로 올라온 문제도 지금 이름으로 모은다.
RENAMED = {
    "브루트포스 알고리즘": "브루트포싱",
    "그래프 이론": "그래프",
    "그리디 알고리즘": "그리디",
    "트리에서의 다이나믹 프로그래밍": "트리dp",
    "비트필드를 이용한 다이나믹 프로그래밍": "비트필드를 이용한 dp",
    "값 / 좌표 압축": "값 및 좌표 압축",
    "임의 정밀도 / 큰 수 연산": "임의 정밀도 및 큰 수 연산",
    "KMP": "kmp",
}

TIERS = {
    "Bronze": "브론즈",
    "Silver": "실버",
    "Gold": "골드",
    "Platinum": "플래티넘",
    "Diamond": "다이아몬드",
    "Ruby": "루비",
    "Master": "마스터",
}
STEPS = {"V": 5, "IV": 4, "III": 3, "II": 2, "I": 1}

LANGUAGES = {
    "py": "Python", "java": "Java", "cc": "C++", "cpp": "C++", "c": "C", "cs": "C#", "kt": "Kotlin",
    "js": "JavaScript", "ts": "TypeScript", "go": "Go", "rs": "Rust", "swift": "Swift", "rb": "Ruby", "sql": "SQL",
}  # fmt: skip


class Level(NamedTuple):
    order: int  # 쉬운 것부터 정렬할 때 쓰는 값
    stage: str  # 표에서 묶는 단위: '실버', 'Lv. 2'
    name: str  # 문제마다 적는 이름: '실버 2', 'Lv. 2'


@dataclass
class Problem:
    site: str
    number: str
    title: str
    level: Level
    link: str
    types: list[str]
    solved_on: str  # '2026-12-25', 모르면 ''
    codes: list[Path]
    # 아래 셋은 records.py 가 채운다. 비어 있으면 목차는 결과 없이 만들어진다.
    marks: dict[Path, str] = field(default_factory=dict)  # 코드 파일마다 적힌 결과: 'O', '△', 'X'
    notes: list[str] = field(default_factory=list)  # 유형 문서에 모아 보여 줄 한 줄
    again: bool = False  # 다시 풀 문제인가


# ── 읽기 ──────────────────────────────────────────────────────────────


def read_problems(root: Path, before: dict[tuple[str, str], Problem] | None = None) -> list[Problem]:
    """모든 문제를 쉬운 것부터 돌려준다. 같은 문제가 두 폴더에 있으면 하나로 합친다.

    before 는 유형이 적혀 있던 지난 README.md 의 내용이다. 백준허브는 난이도와 유형을 받아 오지 못하면 비운 채로 덮어쓴다.
    """
    problems: dict[tuple[str, str], Problem] = {}
    for readme in sorted(root.rglob("README.md")):
        if any(part.startswith(".") for part in readme.relative_to(root).parts):
            continue
        problem = read_problem(readme)
        if problem is None:
            continue
        key = problem.site, problem.number
        if key in problems:
            older, problem = sorted([problems[key], problem], key=lambda p: p.solved_on)
            problem.codes = older.codes + problem.codes
        problems[key] = problem
    for key, problem in problems.items():
        if problem.types == [NO_TYPE] and before and key in before:
            problem.level, problem.types = before[key].level, before[key].types
    return sorted(problems.values(), key=lambda p: (p.level, p.number.zfill(10)))


def read_problem(readme: Path) -> Problem | None:
    problem = parse_problem(readme.read_text(encoding="utf-8", errors="replace"))
    if problem:
        files = [file for file in readme.parent.iterdir() if file.is_file() and is_code(file.name)]
        problem.codes = sorted(files, key=lambda file: (language_order(file), file.name))
    return problem


def parse_problem(text: str) -> Problem | None:
    """README.md 의 글을 읽는다. 백준허브가 만든 것이 아니면 None."""
    head = re.search(r"^# \[(.+?)\] (.+) - (\S+) *\n\s*\[문제 링크\]\((\S+)\)", text, re.MULTILINE)
    if head is None:
        return None
    level, title, number, link = head.groups()
    link = link.replace("//www.", "//")
    host = urlsplit(link).netloc
    day = re.match(r"(\d+)년 (\d+)월 (\d+)일", read_section(text, "제출 일자"))
    return Problem(
        site=SITES.get(host, host),
        number=number,
        title=title,
        level=read_level(level),
        link=link,
        types=read_types(text) or [NO_TYPE],
        solved_on="{}-{:0>2}-{:0>2}".format(*day.groups()) if day else "",
        codes=[],
    )


def read_section(text: str, name: str) -> str:
    """'### 이름' 아래 첫 줄. 비어 있으면 ''."""
    found = re.search(rf"^### {name} *\n\s*(.+)", text, re.MULTILINE)
    return found[1].strip() if found and not found[1].startswith("#") else ""


def read_level(text: str) -> Level:
    tier, _, step = text.partition(" ")
    if tier in TIERS:
        order = list(TIERS).index(tier) * 10 - STEPS.get(step, 0)
        return Level(order, TIERS[tier], f"{TIERS[tier]} {STEPS.get(step, '')}".strip())
    lesson = re.fullmatch(r"(?:level|lv\.?) ?(\d+)", text, re.IGNORECASE)  # 프로그래머스
    if lesson:
        return Level(int(lesson[1]), f"Lv. {lesson[1]}", f"Lv. {lesson[1]}")
    return Level(1000, text, text)


def read_types(text: str) -> list[str]:
    tags = read_section(text, "분류")
    if tags:
        return [] if tags in ("Empty", "분류 없음") else [RENAMED.get(tag, tag) for tag in tags.split(", ")]
    # 프로그래머스는 '코딩테스트 연습 > 스택/큐' 의 마지막 이름이 유형이다.
    # 예전 백준허브는 전각 문자(／)로 적었으므로, 같은 유형이 둘로 나뉘지 않게 맞춘다.
    path = unicodedata.normalize("NFKC", read_section(text, "구분")).split(" > ")
    return path[1:][-1:]


def language(code: Path) -> str:
    return LANGUAGES.get(code.suffix[1:].lower(), "코드")


def language_order(file: Path) -> int:
    return [*LANGUAGES, extension := file.suffix[1:].lower()].index(extension)


def is_code(name: str) -> bool:
    # input1.txt, output1.txt 는 백준허브의 예제 저장 옵션이 만든 파일이다.
    return not (name.endswith(".md") or name.startswith(".") or re.fullmatch(r"(input|output)\d*\.txt", name))


# ── 쓰기 ──────────────────────────────────────────────────────────────


def build(root: Path, problems: list[Problem], top: str = "") -> tuple[str, dict[Path, str]]:
    """README.md 에 넣을 목차와 유형 문서들을 만든다. top 은 목차 위에 적을 한 줄이다."""
    index = [
        f"{START} (아래 '끝' 줄까지는 자동으로 다시 쓰므로 고치지 마세요) -->",
        "",
        *([top, ""] if top else []),
        "## 유형별 목차",
        "",
        "유형 이름을 누르면 그 유형의 문제와 내 코드가 나옵니다. 한 문제가 여러 유형에 들어갈 수 있습니다.",
        "",
    ]
    pages: dict[Path, str] = {}
    sites = group_by(problems, lambda p: p.site)
    for site in sorted(sites, key=lambda name: [*SITES.values(), name].index(name)):
        types = defaultdict(list)
        for problem in sites[site]:
            for name in problem.types:
                types[name].append(problem)
        stages = list(group_by(sites[site], lambda p: p.level.stage))
        columns = [*stages, "다시 풀기"] if any(p.again for p in sites[site]) else stages
        index += [f"### {site} ({len(sites[site])}문제)", ""]
        for group, members in arrange(site, types).items():
            rows = []
            for name, title in members.items():
                # 파일 이름에 쓸 수 없는 문자는 백준허브처럼 전각 문자로 바꾼다.
                file_name = name.translate(str.maketrans('/\\:*?"<>|', "／＼：＊？＂＜＞｜"))
                page = root / PAGES / site / f"{file_name}.md"
                pages[page] = type_page(root, page, title, types[name])
                counts = group_by(types[name], lambda p: p.level.stage)
                counts["다시 풀기"] = [p for p in types[name] if p.again]
                rows.append(
                    [f"[{escape(title)}]({link_to(page, root / 'README.md')})", len(types[name])]
                    + [len(counts[column]) if counts.get(column) else "" for column in columns]
                )
            index += [f"#### {group}", ""] if group else []
            index += table(["유형", "합계", *columns], ["---", "---:", *["---:"] * len(columns)], rows)
    return "\n".join([*index, END]), pages


def arrange(site: str, types: dict[str, list[Problem]]) -> dict[str, dict[str, str]]:
    """{묶음 이름: {유형: 목차에 적을 이름}} 을 목차에 적는 순서로 돌려준다."""
    rest = sorted(types, key=lambda name: (name == NO_TYPE, -len(types[name]), name))
    if site != "백준":
        return {"": {name: name for name in rest}}
    groups = {}
    for group, titles in GROUPS.items():
        members = {title.partition(" (")[0]: title for title in titles.split(", ")}
        groups[group] = {name: title for name, title in members.items() if name in types}
        rest = [name for name in rest if name not in members]
    groups["그 밖의 유형"] = {name: name for name in rest}
    return {group: members for group, members in groups.items() if members}


def type_page(root: Path, page: Path, title: str, problems: list[Problem]) -> str:
    stages = group_by(problems, lambda p: p.level.stage)
    jumps = [f"[{stage} {len(items)}개](#{anchor(stage)})" for stage, items in stages.items()]
    notes = [f"- {note}" for problem in problems for note in problem.notes]
    if notes:
        jumps.append(f"[한 줄 {len(notes)}개](#{anchor(NOTES)})")
    lines = [
        f"{PAGE_MARK}입니다. 고쳐도 새 풀이가 올라오면 다시 써집니다. -->",
        "",
        f"# {escape(title)}",
        "",
        " · ".join(
            [
                f"[← 목차]({link_to(root / 'README.md', page, '#' + anchor('유형별 목차'))})",
                f"{problems[0].site} {len(problems)}문제",
                *jumps,
            ]
        ),
        "",
    ]
    if title == NO_TYPE and problems[0].site == "백준":
        lines += [
            "백준허브가 난이도와 유형을 받아 오지 못한 문제가 여기에 모입니다.",
            "백준의 채점 현황에서 '맞았습니다!!' 옆에 있는 'GitHub에 업로드' 버튼을 누르면 대부분 제자리로 갑니다.",
            "",
        ]
    for stage, items in stages.items():
        rows = [
            [p.level.name, p.number, f"[{escape(p.title)}]({p.link})", code_links(p, page), p.solved_on]
            for p in items
        ]
        lines += [f"## {stage}", ""]
        lines += table(["난이도", "번호", "문제", "내 코드", "푼 날"], ["---", "---:", "---", "---", "---"], rows)
    if notes:
        lines += [f"## {NOTES}", "", *notes, ""]
    return "\n".join(lines)


def code_links(problem: Problem, page: Path) -> str:
    """'Python · Python 2번째 · Java' 처럼 언어 이름에 코드 링크를 건다."""
    seen: dict[str, int] = defaultdict(int)
    links = []
    for code in problem.codes:
        name = language(code)
        seen[name] += 1
        label = name if seen[name] == 1 else f"{name} {seen[name]}번째"
        links.append(f"[{label}]({link_to(code, page)}) {problem.marks.get(code, '')}".rstrip())
    return " · ".join(links)


def group_by(problems: list[Problem], key) -> dict[str, list[Problem]]:
    groups = defaultdict(list)
    for problem in problems:
        groups[key(problem)].append(problem)
    return groups


def table(header: list, align: list, rows: list[list]) -> list[str]:
    return [f"| {' | '.join(map(str, cells))} |" for cells in [header, align, *rows]] + [""]


def escape(text: str) -> str:
    return re.sub(r"([\\`*_\[\]<>|~$&])", r"\\\1", text)


def anchor(heading: str) -> str:
    """GitHub 이 제목에 붙이는 주소: 소문자로 바꾸고, 문장 부호를 지우고, 공백을 - 로 바꾼다."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def link_to(target: Path, page: Path, suffix: str = "") -> str:
    """page 에서 target 으로 가는 상대 주소. 한글은 그대로 두어 원본도 읽을 수 있게 한다."""
    path = Path(os.path.relpath(target, page.parent)).as_posix()
    return "<" + re.sub(r"[%#?<>|\\`]", lambda found: quote(found[0]), path) + suffix + ">"


def write(root: Path, index: str, pages: dict[Path, str]) -> None:
    """목차를 README.md 의 표시 줄 사이에 넣고 문서들을 쓴다."""
    readme = root / "README.md"
    text = readme.read_text(encoding="utf-8") if readme.exists() else ""
    start, end = text.find(START), text.find(END)
    if 0 <= start < end:
        text = text[:start] + index + text[end + len(END) :]
    elif start < 0 and end < 0:
        text = f"{text.rstrip()}\n\n{index}\n".lstrip()
    else:
        sys.exit("README.md 의 유형별 목차 표시 줄이 하나만 남아 있습니다. 남은 줄을 지우면 목차를 새로 만듭니다.")
    pages[readme] = text

    for page, content in pages.items():
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_bytes(content.encode("utf-8"))
    for old in (root / PAGES).rglob("*.md"):  # 이제 문제가 없는 유형의 문서를 지운다.
        if old not in pages and old.read_text(encoding="utf-8").startswith(PAGE_MARK):
            old.unlink()


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    problems = read_problems(root)
    index, pages = build(root, problems)
    write(root, index, pages)
    print(f"문제 {len(problems)}개를 유형 {len(pages) - 1}개로 정리했습니다.")


if __name__ == "__main__":
    main()
