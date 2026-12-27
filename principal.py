import multiprocessing
import sys


def principal() -> int:
    if "--transcribir" in sys.argv[1:2]:
        from whisperlocal.comando import principal as comando

        return comando(sys.argv[2:])
    from whisperlocal.ventana import principal as ventana

    return ventana(sys.argv[1:])


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(principal())
