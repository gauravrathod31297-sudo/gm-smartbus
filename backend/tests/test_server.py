from uvicorn.config import Config


def test_the_real_server_can_answer_websockets():
    # TestClient has its own WebSocket code, so only the server's choice shows a missing library.
    config=Config('app.main:app')
    config.load()
    assert config.ws_protocol_class is not None
