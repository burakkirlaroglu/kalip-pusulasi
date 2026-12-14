import unittest

from kalip_pusulasi.ai_providers import (
    CONTEXT_PROMPT_VERSION,
    AIAnalysisResult,
    AIAnalysisService,
    AIExample,
    AIProviderError,
    ContextAnalysisRequest,
    build_prompt,
    compute_cache_key,
    result_from_cache,
)


def make_request(**overrides):
    defaults = dict(
        target="used to",
        previous_subtitle="I worked there for several years.",
        current_subtitle="I used to work there when I was younger.",
        next_subtitle="But I left a long time ago.",
    )
    defaults.update(overrides)
    return ContextAnalysisRequest(**defaults)


class FakeProvider:
    """Records the request it was called with; never touches the network."""

    def __init__(self, *args):
        self.init_args = args
        self.calls = []

    def analyze_context(self, request):
        self.calls.append(request)
        return AIAnalysisResult(contextual_meaning="fake meaning")


class ContextAnalysisRequestTests(unittest.TestCase):
    def test_request_carries_target_and_full_subtitle_snapshot(self):
        request = make_request()
        self.assertEqual(request.target, "used to")
        self.assertEqual(request.previous_subtitle, "I worked there for several years.")
        self.assertEqual(request.current_subtitle, "I used to work there when I was younger.")
        self.assertEqual(request.next_subtitle, "But I left a long time ago.")

    def test_request_is_immutable(self):
        request = make_request()
        with self.assertRaises(Exception):
            request.target = "something else"

    def test_matched_text_derives_from_span_when_present(self):
        request = make_request(match_start=2, match_end=9)
        self.assertEqual(request.matched_text, "used to")

    def test_matched_text_is_empty_without_a_valid_span(self):
        request = make_request()  # match_start/match_end default to -1
        self.assertEqual(request.matched_text, "")

    def test_matched_text_reflects_actual_inflected_form_not_canonical_term(self):
        request = make_request(
            target="succeed",
            current_subtitle="She finally succeeded.",
            match_start=12, match_end=21,
        )
        self.assertEqual(request.matched_text, "succeeded")
        self.assertNotEqual(request.matched_text, request.target)

    def test_prompt_includes_actual_match_section_when_it_differs_from_target(self):
        request = make_request(
            target="figure out",
            current_subtitle="I finally figured it out.",
            match_start=10, match_end=24,
        )
        prompt = build_prompt(request)
        self.assertIn("figure out", prompt)
        self.assertIn("figured it out", prompt)
        self.assertIn("ACTUAL MATCH", prompt)

    def test_prompt_omits_actual_match_section_when_it_equals_target(self):
        request = make_request(
            target="used to", current_subtitle="I used to work there.",
            match_start=2, match_end=9,
        )
        prompt = build_prompt(request)
        self.assertNotIn("ACTUAL MATCH", prompt)

    def test_prompt_omits_actual_match_section_without_a_span(self):
        request = make_request()
        prompt = build_prompt(request)
        self.assertNotIn("ACTUAL MATCH", prompt)

    def test_prompt_includes_all_four_fields(self):
        request = make_request()
        prompt = build_prompt(request)
        self.assertIn(request.target, prompt)
        self.assertIn(request.previous_subtitle, prompt)
        self.assertIn(request.current_subtitle, prompt)
        self.assertIn(request.next_subtitle, prompt)


class CacheKeyTests(unittest.TestCase):
    def test_same_inputs_produce_same_key(self):
        request = make_request()
        a = compute_cache_key(request, "ollama", "llama3.1", "v2")
        b = compute_cache_key(request, "ollama", "llama3.1", "v2")
        self.assertEqual(a, b)

    def test_different_provider_produces_different_key(self):
        request = make_request()
        a = compute_cache_key(request, "ollama", "llama3.1", "v2")
        b = compute_cache_key(request, "openai", "llama3.1", "v2")
        self.assertNotEqual(a, b)

    def test_different_model_produces_different_key(self):
        request = make_request()
        a = compute_cache_key(request, "ollama", "llama3.1", "v2")
        b = compute_cache_key(request, "ollama", "mistral", "v2")
        self.assertNotEqual(a, b)

    def test_different_prompt_version_produces_different_key(self):
        request = make_request()
        a = compute_cache_key(request, "ollama", "llama3.1", "v2")
        b = compute_cache_key(request, "ollama", "llama3.1", "v3")
        self.assertNotEqual(a, b)

    def test_default_prompt_version_matches_module_constant(self):
        request = make_request()
        explicit = compute_cache_key(request, "ollama", "llama3.1", CONTEXT_PROMPT_VERSION)
        implicit = compute_cache_key(request, "ollama", "llama3.1")
        self.assertEqual(explicit, implicit)

    def test_different_match_span_produces_different_key(self):
        # Two distinct real occurrences ("to" appearing twice) could share
        # identical previous/current/next text; the span must still
        # disambiguate them in the cache.
        text = "I went to the office to talk to my manager."
        first = make_request(target="to", current_subtitle=text, match_start=7, match_end=9)
        second = make_request(target="to", current_subtitle=text, match_start=21, match_end=23)
        a = compute_cache_key(first, "ollama", "llama3.1")
        b = compute_cache_key(second, "ollama", "llama3.1")
        self.assertNotEqual(a, b)


class ResultConversionTests(unittest.TestCase):
    def test_result_from_cache_rebuilds_common_result_shape(self):
        cached = {
            "contextual_meaning": "m", "grammar_role": "g", "pattern_or_type": "p",
            "explanation_tr": "e", "confusion_note": "c",
            "examples": [{"english": "I did it.", "turkish": "Yaptım."}],
            "provider": "ollama", "model": "llama3.1", "generated_at": "now",
        }
        result = result_from_cache(cached)
        self.assertIsInstance(result, AIAnalysisResult)
        self.assertEqual(result.contextual_meaning, "m")
        self.assertEqual(result.examples, [AIExample(english="I did it.", turkish="Yaptım.")])

    def test_result_from_cache_tolerates_missing_optional_fields(self):
        result = result_from_cache({"contextual_meaning": "m"})
        self.assertEqual(result.contextual_meaning, "m")
        self.assertEqual(result.grammar_role, "")
        self.assertEqual(result.examples, [])


class AIAnalysisServiceDispatchTests(unittest.TestCase):
    """Provider-specific network code (OpenAIProvider/AnthropicProvider/
    OllamaProvider) is never instantiated in these tests — a FakeProvider is
    injected instead, so no real API keys or network calls are involved."""

    def _service(self, env):
        return AIAnalysisService(
            env=env,
            provider_classes={"openai": FakeProvider, "anthropic": FakeProvider, "ollama": FakeProvider},
        )

    def test_openai_selected_calls_openai_provider_only(self):
        service = self._service({"OPENAI_API_KEY": "fake-key-not-real"})
        provider = service.create_provider("openai")
        self.assertIsInstance(provider, FakeProvider)
        request = make_request()
        provider.analyze_context(request)
        self.assertEqual(provider.calls, [request])

    def test_anthropic_selected_calls_anthropic_provider_only(self):
        service = self._service({"ANTHROPIC_API_KEY": "fake-key-not-real"})
        provider = service.create_provider("anthropic")
        self.assertIsInstance(provider, FakeProvider)

    def test_ollama_selected_calls_ollama_provider_without_requiring_a_key(self):
        service = self._service({})
        provider = service.create_provider("ollama")
        self.assertIsInstance(provider, FakeProvider)

    def test_analyze_dispatches_to_the_selected_provider_class(self):
        service = self._service({"OPENAI_API_KEY": "fake-key-not-real"})
        request = make_request()
        result = service.analyze("openai", request)
        self.assertIsInstance(result, AIAnalysisResult)

    def test_missing_api_key_raises_configuration_error(self):
        service = self._service({})  # no OPENAI_API_KEY set
        with self.assertRaises(AIProviderError):
            service.create_provider("openai")

    def test_missing_api_key_error_message_is_a_clear_turkish_message(self):
        service = self._service({})
        try:
            service.create_provider("openai")
            self.fail("expected AIProviderError")
        except AIProviderError as error:
            self.assertIn("OpenAI", str(error))
            self.assertIn("yapılandırılmamış", str(error))

    def test_no_silent_fallback_to_a_different_provider(self):
        # OpenAI is unconfigured; Ollama is always "configured" (local).
        service = self._service({})
        with self.assertRaises(AIProviderError):
            service.create_provider("openai")
        # Confirm the failure didn't quietly hand back some other provider.
        # (create_provider either returns the requested provider or raises —
        # there is no code path that returns a substitute.)

    def test_status_for_never_exposes_the_api_key_value(self):
        secret = "sk-super-secret-value-should-never-leak"
        service = self._service({"OPENAI_API_KEY": secret})
        status = service.status_for("openai")
        self.assertNotIn(secret, str(status))
        self.assertTrue(status.configured)

    def test_ollama_is_always_configured_for_offline_use(self):
        service = self._service({})
        status = service.status_for("ollama")
        self.assertTrue(status.configured)

    def test_all_statuses_covers_all_three_providers(self):
        service = self._service({})
        keys = {status.key for status in service.all_statuses()}
        self.assertEqual(keys, {"openai", "anthropic", "ollama"})


if __name__ == "__main__":
    unittest.main()
