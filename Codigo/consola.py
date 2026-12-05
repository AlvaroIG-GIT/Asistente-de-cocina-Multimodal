
from asistente import Assistant, load_recipes
from habla import Speaker

TECLAS = {"s": "NEXT", "a": "PREV", "r": "REPEAT", "p": "PAUSE", "k": "RESUME"}


def mostrar(bot, voz, ev):
    if ev == "SPEAK":
        print(f"\n== {bot.titulo} ==\n{bot.texto}\n")
        voz.say(bot.spoken)
    elif ev == "STOP":
        voz.stop()
        print("\n[VOZ CORTADA] (el texto sigue en pantalla)\n")
    else:
        print("(no hace nada en este estado)")


def main():
    recipes = load_recipes()
    claves = list(recipes)
    bot = Assistant(recipes)
    voz = Speaker()
    print("s=siguiente  a=anterior  r=repetir  p=pausa  k=sigue  "
          f"1-{len(claves)}=receta  q=salir")
    mostrar(bot, voz, "SPEAK")
    while True:
        tecla = input("> ").strip().lower()
        if tecla == "q":
            break
        if tecla.isdigit() and 1 <= int(tecla) <= len(claves):
            mostrar(bot, voz, bot.handle("SELECT", claves[int(tecla) - 1]))
        elif tecla in TECLAS:
            mostrar(bot, voz, bot.handle(TECLAS[tecla]))


if __name__ == "__main__":
    main()
