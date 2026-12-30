// Página fixa da janela do bot (ver "Janela do bot" em comum.js).
const janela = () => chrome.windows.getCurrent({ populate: true });
const minimizar = async () => chrome.windows.update((await janela()).id, { state: "minimized" });

// O navegador reabriu a última sessão: a janela volta minimizada, sem esperar a
// próxima leitura. Com outra guia aberta nela, fica como está.
janela().then(({ state, tabs }) => { if (state !== "minimized" && tabs.length === 1) minimizar(); });

document.getElementById("minimizar").addEventListener("click", minimizar);
document.getElementById("nova").addEventListener("click", async () => {
  await minimizar();
  await chrome.windows.create({ focused: true });
});
