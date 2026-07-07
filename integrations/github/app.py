"""GitHub App PR review handler."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agents.review.agent import ReviewAgent
from agents.review.aggregator import ReviewDecision
from integrations.github.client import GitHubClient
from integrations.github.webhooks import PullRequestEvent


@dataclass
class ReviewHandlerResult:
    posted_comment: bool
    check_run: dict[str, Any] | None
    labels: list[str]
    reviewers_requested: list[str]
    review_result: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "posted_comment": self.posted_comment,
            "check_run": self.check_run,
            "labels": self.labels,
            "reviewers_requested": self.reviewers_requested,
            "review_result": self.review_result,
        }


class GitHubReviewHandler:
    """Handle PR webhooks and publish review results to GitHub."""

    CHECK_NAME = "delivery-ai/review"

    def __init__(
        self,
        client: GitHubClient | None = None,
        agent: ReviewAgent | None = None,
    ) -> None:
        self.client = client or GitHubClient()
        self.agent = agent or ReviewAgent()

    def handle_pr_event(
        self, event: PullRequestEvent, files: list[dict] | None = None
    ) -> ReviewHandlerResult:
        if event.action not in {"opened", "synchronize", "reopened", "ready_for_review"}:
            return ReviewHandlerResult(
                posted_comment=False,
                check_run=None,
                labels=[],
                reviewers_requested=[],
                review_result={"skipped": True, "reason": f"action={event.action}"},
            )

        if files is None:
            files = self.client.get_pr_files(event.owner, event.repo, event.pr_number)

        pr_ref = f"{event.owner}/{event.repo}#{event.pr_number}"
        result = self.agent.review_pr(files, pr_title=event.title, pr_ref=pr_ref)

        posted = False
        check_run = None
        labels: list[str] = []
        reviewers: list[str] = []

        if self.client.config.token:
            self.client.create_issue_comment(
                event.owner, event.repo, event.pr_number, result.comment
            )
            posted = True

            check_run = self.client.create_check_run(
                event.owner,
                event.repo,
                head_sha=event.head_sha,
                name=self.CHECK_NAME,
                conclusion=result.check_conclusion,
                summary=result.check_summary,
                details=result.comment[:65000],
            )

            labels = [f"ai-review:{result.risk_tier}", f"ai-decision:{result.decision}"]
            self.client.add_labels(event.owner, event.repo, event.pr_number, labels)

            if result.decision in {ReviewDecision.ESCALATE.value, ReviewDecision.BLOCK.value}:
                reviewers = ["@senior-reviewers"]
                try:
                    self.client.request_reviewers(
                        event.owner, event.repo, event.pr_number, reviewers
                    )
                except Exception:
                    reviewers = []

        return ReviewHandlerResult(
            posted_comment=posted,
            check_run=check_run,
            labels=labels,
            reviewers_requested=reviewers,
            review_result=result.to_dict(),
        )
