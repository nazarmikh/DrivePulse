"""Faithful LLM-facing JSON compaction for model context; full MCP/storage contracts stay intact."""
import json


def compact_json(text, name=None):
    try:
        value = json.loads(text)
        if name == 'get_smart_history' and isinstance(value, dict):
            omitted = False
            for series in value.get('series', []):
                for point in series.get('points', []):
                    if 'normalized' in point and point['normalized'] is None:
                        del point['normalized']
                        omitted = True
            if omitted:
                value['normalized_measurements'] = 'unavailable where omitted'
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    except (ValueError, TypeError):
        # MCP textual errors are useful as-is; the separate is_error flag is preserved.
        return text


def oversize_error(name):
    advice = {
        'find_drives': 'Reduce limit per family, specify one family, or request fewer SMART criteria.',
        'get_smart_history': 'Request fewer SMART attributes or a shorter available window.',
        'search_knowledge': 'Request fewer passages with a smaller top_k.',
        'explain_prediction': 'Request fewer contributors with a smaller top_n.',
        'get_drive_evidence': 'Use a more focused prediction, explanation or telemetry tool.',
    }.get(name, 'Request a smaller result using supported filters or more focused tools.')
    return json.dumps({'error': 'tool_result_too_large', 'message':
        'Result rejected; none of its evidence was delivered. ' + advice,
        'retryable': True}, separators=(',', ':'))
