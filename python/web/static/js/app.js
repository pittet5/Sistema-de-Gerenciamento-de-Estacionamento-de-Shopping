/* Comportamentos comuns: CSRF nas requisições, confirmação, impressão, lembrar operador,
   filtros e atualização automática da grade de vagas. */
(function () {
  "use strict";

  // Operador: lembra a última escolha neste navegador (só conveniência, sem dado sensível).
  document.querySelectorAll("select[data-lembrar]").forEach(function (select) {
    var chave = "parking:" + select.dataset.lembrar;
    try {
      if (!select.value) { select.value = localStorage.getItem(chave) || ""; }
      select.addEventListener("change", function () { localStorage.setItem(chave, select.value); });
    } catch (e) { /* armazenamento indisponível: segue sem lembrar */ }
  });

  // Placa sempre em maiúsculas e sem símbolos.
  document.querySelectorAll("input.entrada-placa").forEach(function (campo) {
    campo.addEventListener("input", function () {
      var pos = campo.selectionStart;
      campo.value = campo.value.toUpperCase().replace(/[^A-Z0-9]/g, "");
      campo.setSelectionRange(pos, pos);
    });
  });

  document.querySelectorAll("form[data-confirmar]").forEach(function (form) {
    form.addEventListener("submit", function (ev) {
      if (!window.confirm(form.dataset.confirmar)) { ev.preventDefault(); }
    });
  });

  document.querySelectorAll("[data-imprimir]").forEach(function (botao) {
    botao.addEventListener("click", function () { window.print(); });
  });

  // Grade de vagas do painel: filtros por status/setor e atualização a cada 15 s.
  var grade = document.getElementById("grade");
  if (!grade) { return; }
  var filtroStatus = "";
  var seletorSetor = document.getElementById("filtro-setor");

  function aplicarFiltros() {
    var setor = seletorSetor ? seletorSetor.value : "";
    grade.querySelectorAll(".setor").forEach(function (s) {
      var visivelSetor = !setor || s.dataset.setor === setor;
      var algumaVisivel = false;
      s.querySelectorAll(".baia").forEach(function (b) {
        var ok = !filtroStatus || b.dataset.status === filtroStatus;
        b.hidden = !ok;
        if (ok) { algumaVisivel = true; }
      });
      s.hidden = !visivelSetor || !algumaVisivel;
    });
    grade.querySelectorAll(".resumo__item").forEach(function (item) {
      item.setAttribute("aria-pressed", String(item.dataset.status === filtroStatus));
    });
  }

  grade.addEventListener("click", function (ev) {
    var item = ev.target.closest(".resumo__item");
    if (!item) { return; }
    filtroStatus = filtroStatus === item.dataset.status ? "" : item.dataset.status;
    aplicarFiltros();
  });
  if (seletorSetor) { seletorSetor.addEventListener("change", aplicarFiltros); }

  function atualizar() {
    if (document.hidden) { return; }
    fetch(grade.dataset.url, { headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { return r.ok ? r.text() : Promise.reject(new Error(r.status)); })
      .then(function (html) { grade.innerHTML = html; aplicarFiltros(); })
      .catch(function () { /* mantém a grade atual se a rede ou o banco falhar */ });
  }
  setInterval(atualizar, 15000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) { atualizar(); } });
})();
