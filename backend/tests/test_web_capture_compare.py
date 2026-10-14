"""Detección de cambios entre dos visitas de la misma web (web_capture_service.compare)."""

from app.models.web_capture import WebCapture
from app.services.web_capture_service import compare

BASE_HASH = "0" * 16


def visual(bits: int) -> str:
    """dHash a `bits` de distancia de BASE_HASH."""
    return format((1 << bits) - 1, "016x")


def previous(**overrides) -> WebCapture:
    data = {
        "reachable": True,
        "final_url": "https://ejemplo.com/login",
        "status_code": 200,
        "title": "Acceso clientes",
        "text_hash": "texto-1",
        "visual_hash": BASE_HASH,
    }
    return WebCapture(**{**data, **overrides})


def current(**overrides) -> dict:
    data = {
        "reachable": True,
        "final_url": "https://ejemplo.com/login",
        "status": 200,
        "title": "Acceso clientes",
        "text_hash": "texto-1",
        "visual_hash": BASE_HASH,
    }
    return {**data, **overrides}


def test_primera_captura_no_es_un_cambio():
    assert compare(None, current()) == (False, None)


def test_misma_web_sin_cambios():
    assert compare(previous(), current()) == (False, None)


def test_deja_de_responder():
    assert compare(previous(), current(reachable=False)) == (True, "Deja de responder")


def test_vuelve_a_responder():
    assert compare(previous(reachable=False), current()) == (True, "Vuelve a responder")


def test_sigue_sin_responder_no_es_un_cambio():
    assert compare(previous(reachable=False), current(reachable=False)) == (False, None)


def test_url_final_igual_salvo_barra_final_y_mayusculas_del_host():
    cur = current(final_url="https://EJEMPLO.com/login/")
    assert compare(previous(), cur) == (False, None)


def test_url_final_distinta():
    changed, summary = compare(previous(), current(final_url="https://otro.com/"))
    assert changed
    assert "URL final" in summary


def test_codigo_http_distinto():
    changed, summary = compare(previous(), current(status=404))
    assert changed
    assert "Código HTTP: 200 → 404" in summary


def test_titulo_distinto():
    changed, summary = compare(previous(), current(title="Cuenta suspendida"))
    assert changed
    assert "Título" in summary


def test_aspecto_muy_distinto_aunque_el_texto_sea_igual():
    changed, summary = compare(previous(), current(visual_hash=visual(10)))
    assert changed
    assert "Aspecto visual (distancia 10/64)" in summary


def test_texto_distinto_con_algo_de_cambio_visual():
    changed, summary = compare(previous(), current(text_hash="texto-2", visual_hash=visual(5)))
    assert changed
    assert "Contenido de texto" in summary


def test_texto_distinto_sin_apenas_cambio_visual_no_cuenta():
    # Tokens, fechas o anuncios cambian el texto en cada visita: solo no basta.
    assert compare(previous(), current(text_hash="texto-2", visual_hash=visual(4))) == (False, None)


def test_texto_distinto_sin_hash_visual_no_cuenta():
    cur = current(text_hash="texto-2", visual_hash=None)
    assert compare(previous(), cur) == (False, None)


def test_varios_motivos_en_el_resumen():
    changed, summary = compare(previous(), current(status=500, title="Error"))
    assert changed
    assert summary.startswith("Cambió: ")
    assert "Código HTTP" in summary
    assert "Título" in summary
