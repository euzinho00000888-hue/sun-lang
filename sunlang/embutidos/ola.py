"""Plugin de exemplo. Use na Sun:  importar "ola"  ->  ola.saudar("Ana")"""


def register(sun):
    @sun.function()
    def saudar(nome):
        return f"Olá, {nome}! (vindo de um plugin Python)"

    @sun.function("aplicar_duas_vezes")
    def aplicar(f, x):
        # 'f' é uma função Sun; sun.call chama ela a partir do Python
        return sun.call(f, sun.call(f, x))

    sun.constant("versao", "1.0")
