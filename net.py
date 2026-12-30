"""¿Hay internet? y mensajes de error que se entiendan."""
import socket

HOSTS = ("www.youtube.com", "github.com")


def online(timeout=4):
    """Bloquea unos segundos como mucho: llamar desde un hilo."""
    for host in HOSTS:
        try:
            socket.create_connection((host, 443), timeout).close()
            return True
        except OSError:
            pass
    return False


_KINDS = (
    ("age", ("confirm your age", "age-restricted"), "Ese video pide iniciar sesión para verificar la edad"),
    ("limit", ("not a bot", "http error 429", "too many requests"), "YouTube está limitando los pedidos. Probá en unos minutos"),
    ("unavailable", ("video unavailable", "private video", "has been removed", "not available in your country",
                     "members-only", "account associated with this video"), "Ese video no está disponible"),
    ("network", ("getaddrinfo", "name resolution", "network is unreachable", "timed out", "connection refused",
                 "connection reset", "urlopen error", "failed to resolve", "unable to connect"), "No hay conexión a internet"),
    ("youtube", ("http error 403", "nsig", "signature", "requested format", "unable to extract", "sin url de audio"),
     "YouTube cambió algo. Fijate si hay una versión nueva de VOLTONE"),
)


def explain(error):
    """(tipo, mensaje). Si no se reconoce, el tipo es «other» y se devuelve el texto original."""
    text = str(error or "")
    low = text.lower()
    for kind, needles, message in _KINDS:
        if any(n in low for n in needles):
            return kind, message
    return "other", text
