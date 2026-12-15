import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from lampworks.desktop import janela

    janela()
