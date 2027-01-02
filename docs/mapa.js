// Mapa dos radares publicados: lê o brasil/radares.csv do repositório e desenha. Nada é enviado a lugar nenhum.
"use strict";
(function () {
  const DADOS = "https://raw.githubusercontent.com/Murkiriel/pardal/main/brasil/radares.csv";
  const REPO = "https://github.com/Murkiriel/pardal";
  const TIPOS = { FIXED: "Radar de velocidade", SECTION: "Velocidade média no trecho", RED_LIGHT: "Avanço de sinal" };
  const ROSA = ["norte", "nordeste", "leste", "sudeste", "sul", "sudoeste", "oeste", "noroeste"];

  const estado = document.getElementById("estado");
  const filtro = document.getElementById("filtro");
  const mapa = L.map("mapa", { preferCanvas: true });
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; colaboradores do <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
  }).addTo(mapa);
  const camada = L.layerGroup().addTo(mapa);

  // o endereço guarda o lugar: #zoom/latitude/longitude
  const vista = /^#(\d{1,2})\/(-?\d+(?:\.\d+)?)\/(-?\d+(?:\.\d+)?)$/.exec(location.hash);
  if (vista) mapa.setView([Number(vista[2]), Number(vista[3])], Number(vista[1]));
  else mapa.setView([-14.5, -52], 4);
  mapa.on("moveend", function () {
    const c = mapa.getCenter();
    history.replaceState(null, "", "#" + mapa.getZoom() + "/" + c.lat.toFixed(5) + "/" + c.lng.toFixed(5));
  });

  // o radares.csv não tem vírgula dentro de campo: uma linha, um radar
  function ler(texto) {
    const linhas = texto.split(/\r?\n/).filter(Boolean);
    const nomes = linhas.shift().split(",");
    return linhas.map(function (linha) {
      const campos = linha.split(",");
      return Object.fromEntries(nomes.map(function (n, i) { return [n, campos[i] || ""]; }));
    });
  }

  const FILTROS = {
    todos: function (r) { return r.active !== "0"; },
    duas: function (r) { return r.active !== "0" && r.source.includes("+"); },
    osm: function (r) { return r.active !== "0" && r.source === "OSM"; },
    fora: function (r) { return r.active !== "0" && !r.source.split("+").includes("OSM"); },
    inativos: function (r) { return r.active === "0"; }
  };

  function elemento(tag, texto) {
    const e = document.createElement(tag);
    e.textContent = texto;
    return e;
  }

  function ligacao(texto, endereco) {
    const a = elemento("a", texto);
    a.href = endereco;
    a.target = "_blank";
    a.rel = "noopener";
    return a;
  }

  // o texto vem do arquivo: entra como texto, nunca como HTML
  function ficha(r) {
    const onde = r.lat + "," + r.lng;
    const caixa = document.createElement("div");
    caixa.className = "radar";
    caixa.append(elemento("strong", (TIPOS[r.kind] || r.kind) + (r.limit_kmh ? ", " + r.limit_kmh + " km/h" : "")));
    caixa.append(elemento("p", "Fonte: " + r.source.split("+").join(", ") + (r.active === "0" ? " (desativado)" : "")));
    if (r.direction_deg) caixa.append(elemento("p", "Vale para quem vai para o " + ROSA[Math.round(r.direction_deg / 45) % 8] +
      " (" + r.direction_deg + "°)"));
    caixa.append(elemento("p", onde));
    const consulta = new URLSearchParams({
      template: "dado-errado.yml", title: "Dado errado: " + onde, lugar: onde,
      arquivo: [r.lat, r.lng, r.kind, r.limit_kmh, r.source, r.active, r.end_lat, r.end_lng, r.direction_deg].join(",")
    });
    caixa.append(ligacao("Está errado? Avise", REPO + "/issues/new?" + consulta));
    const osm = "https://www.openstreetmap.org/" + (r.source === "OSM" ? "edit" : "") + "#map=19/" + r.lat + "/" + r.lng;
    caixa.append(ligacao(r.source === "OSM" ? "Corrigir no OpenStreetMap" : "Ver no OpenStreetMap", osm));
    return caixa;
  }

  let radares = [];
  function desenhar() {
    camada.clearLayers();
    let n = 0;
    radares.filter(FILTROS[filtro.value]).forEach(function (r) {
      const cor = r.active === "0" ? "#6b7280" : r.kind === "RED_LIGHT" ? "#d99a00" : "#c62828";
      const ponto = [Number(r.lat), Number(r.lng)];
      L.circleMarker(ponto, { radius: 5, weight: 1, color: "#fff", fillColor: cor, fillOpacity: 0.9 })
        .bindPopup(function () { return ficha(r); })
        .addTo(camada);
      if (r.end_lat && r.end_lng) {
        L.polyline([ponto, [Number(r.end_lat), Number(r.end_lng)]], { color: cor, weight: 2, dashArray: "6 6" }).addTo(camada);
      }
      n += 1;
    });
    estado.textContent = n.toLocaleString("pt-BR") + " radares";
  }

  filtro.addEventListener("change", desenhar);
  document.getElementById("aqui").addEventListener("click", function () {
    mapa.locate({ setView: true, maxZoom: 15 });
  });
  mapa.on("locationerror", function () { estado.textContent = "Não deu para saber onde você está."; });

  fetch(DADOS)
    .then(function (resposta) {
      if (!resposta.ok) throw new Error(resposta.status);
      return resposta.text();
    })
    .then(function (texto) {
      radares = ler(texto);
      desenhar();
    })
    .catch(function () {
      estado.textContent = "Os radares não carregaram. Tente de novo mais tarde ou baixe os arquivos na página do projeto.";
    });
})();
