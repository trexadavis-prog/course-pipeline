from scripts.render_architecture_layers import OUTPUT, render


def test_architecture_layer_diagram_matches_the_enforced_contract():
    assert OUTPUT.read_text(encoding="utf-8") == render()
