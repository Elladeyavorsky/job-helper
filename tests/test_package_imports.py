"""El paquete job_helper, sus capas y sus adaptadores se importan."""

import importlib

import pytest


@pytest.mark.parametrize(
    "module_name",
    [
        "job_helper",
        "job_helper.application",
        "job_helper.application.profile_source",
        "job_helper.application.criteria_source",
        "job_helper.application.check_profile_and_criteria",
        "job_helper.application.offer_source",
        "job_helper.application.select_offers",
        "job_helper.application.offer_scorer",
        "job_helper.application.score_offers",
        "job_helper.application.offer_summaries",
        "job_helper.application.scoring_retry",
        "job_helper.application.select_and_score_offers",
        "job_helper.application.offer_store",
        "job_helper.application.mark_offer",
        "job_helper.application.unmark_offer",
        "job_helper.application.activity_log",
        "job_helper.application.offer_board",
        "job_helper.application.read_linkedin_offers",
        "job_helper.application.linkedin_session",
        "job_helper.application.log_in_to_linkedin",
        "job_helper.domain",
        "job_helper.domain.errors",
        "job_helper.domain.modality",
        "job_helper.domain.profile",
        "job_helper.domain.criteria",
        "job_helper.domain.offer",
        "job_helper.domain.offer_selection",
        "job_helper.domain.offer_scoring",
        "job_helper.domain.offer_tracking",
        "job_helper.domain.text_match",
        "job_helper.domain.linkedin_activity",
        "job_helper.infrastructure",
        "job_helper.infrastructure.browser",
        "job_helper.infrastructure.browser.chrome_linkedin_session",
        "job_helper.infrastructure.ai",
        "job_helper.infrastructure.ai.ollama_offer_scorer",
        "job_helper.infrastructure.ai.scoring_prompt",
        "job_helper.infrastructure.ai.scoring_schema",
        "job_helper.infrastructure.storage",
        "job_helper.infrastructure.storage.criteria_schema",
        "job_helper.infrastructure.storage.markdown_profile_source",
        "job_helper.infrastructure.storage.yaml_criteria_source",
        "job_helper.infrastructure.storage.yaml_keys",
        "job_helper.infrastructure.storage.yaml_document",
        "job_helper.infrastructure.storage.offer_schema",
        "job_helper.infrastructure.storage.yaml_offer_source",
        "job_helper.infrastructure.storage.sqlite_offer_store",
        "job_helper.infrastructure.storage.text_activity_log",
        "job_helper.composition",
        "job_helper.login",
    ],
)
def test_module_imports(module_name: str) -> None:
    importlib.import_module(module_name)
