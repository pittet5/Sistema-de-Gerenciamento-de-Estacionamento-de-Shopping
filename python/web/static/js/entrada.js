/* Tela de entrada: consulta a placa e mostra os campos do cliente só quando o veículo é novo. */
(function () {
  "use strict";
  var placa = document.getElementById("placa");
  var status = document.getElementById("placa-status");
  var novo = document.getElementById("novo-veiculo");
  var categoria = document.getElementById("categoria_id");
  var vaga = document.getElementById("vaga_id");
  var temporizador = null;

  function mensagem(texto, tipo) {
    status.textContent = texto;
    status.className = "campo__ajuda" + (tipo ? " campo__ajuda--" + tipo : "");
  }

  function consultar() {
    var valor = placa.value.trim();
    if (valor.length < 7) { mensagem(""); novo.hidden = true; return; }
    fetch(placa.dataset.lookupUrl + "?placa=" + encodeURIComponent(valor))
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, dados: d }; }); })
      .then(function (res) {
        if (!res.ok) { mensagem(res.dados.erro, "erro"); novo.hidden = true; return; }
        var d = res.dados;
        if (d.ja_estacionado) {
          mensagem("Este veículo já está na vaga " + d.vaga + ". Registre a saída antes de uma nova entrada.", "erro");
          novo.hidden = true;
        } else if (d.encontrado) {
          mensagem("Cliente: " + d.cliente + (d.modelo ? " · " + d.modelo : ""), "ok");
          novo.hidden = true;
        } else {
          mensagem("Veículo novo. Informe os dados do cliente abaixo.");
          novo.hidden = false;
        }
      })
      .catch(function () { mensagem("Não foi possível consultar a placa agora."); });
  }

  placa.addEventListener("input", function () { clearTimeout(temporizador); temporizador = setTimeout(consultar, 300); });
  if (placa.value) { consultar(); }

  // Escolher uma vaga específica dispensa a categoria, e vice-versa.
  vaga.addEventListener("change", function () { if (vaga.value) { categoria.value = ""; } });
  categoria.addEventListener("change", function () { if (categoria.value) { vaga.value = ""; } });
})();
