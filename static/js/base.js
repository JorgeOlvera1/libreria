console.log("Librería lista: base.js cargado correctamente.");

document.addEventListener("DOMContentLoaded", () => {
    const spanAnio = document.getElementById("anio-actual");
    if (spanAnio) {
        spanAnio.textContent = new Date().getFullYear();
    }

    const rutaActual = window.location.pathname;
    const enlaces = document.querySelectorAll(".navbar-nav .nav-link");
    enlaces.forEach((enlace) => {
        if (enlace.getAttribute("href") === rutaActual) {
            enlace.classList.add("active");
            enlace.setAttribute("aria-current", "page");
        }
    });
});