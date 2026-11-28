"""Skill graph for V9 (GraphRAG-lite): skill -> project -> {industry, outcome, items}."""
from __future__ import annotations

from collections import defaultdict


class SkillGraph:
    def __init__(self, items: list[dict]) -> None:
        self.skill_projects: dict[str, set[str]] = defaultdict(set)
        self.project_items: dict[str, list[str]] = defaultdict(list)
        self.project_industry: dict[str, str] = {}
        self.project_wins: dict[str, int] = defaultdict(int)
        for it in items:
            p = it.get("project")
            if not p:
                continue
            if it["type"] == "past_proposal":
                self.project_wins[p] += {"won": 2, "replied": 1}.get(it.get("outcome") or "", 0)
                continue
            self.project_items[p].append(it["id"])
            if it.get("client_industry"):
                self.project_industry[p] = it["client_industry"]
            for s in it.get("skills", []):
                self.skill_projects[s.lower()].add(p)

    def projects_for(self, skills: list[str], industry: str | None = None) -> list[tuple[str, float]]:
        score: dict[str, float] = defaultdict(float)
        for s in skills:
            for p in self.skill_projects.get(s.lower(), ()):
                score[p] += 1.0
        for p in list(score):
            if industry and self.project_industry.get(p) == industry:
                score[p] += 0.5
            score[p] += 0.05 * min(self.project_wins.get(p, 0), 10)
        return sorted(score.items(), key=lambda x: -x[1])

    def have_i_done(self, skill: str, industry: str) -> list[str]:
        return [p for p in self.skill_projects.get(skill.lower(), ()) if self.project_industry.get(p) == industry]
