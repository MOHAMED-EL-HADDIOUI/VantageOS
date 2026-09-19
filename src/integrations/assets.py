"""Mock asset manager for the creative vertical."""

from __future__ import annotations

from typing import Any


class MockAssetManager:
    def __init__(self) -> None:
        self.assets: dict[str, dict[str, Any]] = {
            "AST-201": {
                "asset_id": "AST-201",
                "title": "Launch hero v3",
                "kind": "image",
                "project": "PRJ-NOVA",
                "tags": ["hero", "launch"],
            }
        }
        self.projects: dict[str, dict[str, Any]] = {
            "PRJ-NOVA": {"project_id": "PRJ-NOVA", "name": "Nova launch", "status": "active"}
        }
        self._seq = 300

    def inspect(self, asset_id: str) -> dict[str, Any]:
        asset = self.assets.get(asset_id)
        if asset is None:
            raise KeyError(f"Unknown asset: {asset_id!r}")
        return dict(asset)

    def find(self, query: str = "", kind: str = "") -> dict[str, Any]:
        matches = [
            a
            for a in self.assets.values()
            if (not query or query.lower() in (a["title"] + " " + " ".join(a["tags"])).lower())
            and (not kind or a["kind"] == kind)
        ]
        return {"matches": matches, "count": len(matches)}

    def create(self, title: str, kind: str, project: str) -> dict[str, Any]:
        self._seq += 1
        asset_id = f"AST-{self._seq}"
        record = {
            "asset_id": asset_id,
            "title": title,
            "kind": kind,
            "project": project,
            "tags": [],
        }
        self.assets[asset_id] = record
        return dict(record)

    def project_context(self, project_id: str) -> dict[str, Any]:
        project = self.projects.get(project_id)
        if project is None:
            raise KeyError(f"Unknown project: {project_id!r}")
        assets = [a for a in self.assets.values() if a["project"] == project_id]
        return {"project": dict(project), "assets": assets}

    def update_metadata(self, asset_id: str, tags: list[str]) -> dict[str, Any]:
        asset = self.assets.get(asset_id)
        if asset is None:
            raise KeyError(f"Unknown asset: {asset_id!r}")
        asset["tags"] = sorted(set(asset["tags"]) | set(tags))
        return dict(asset)
