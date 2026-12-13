// Copy-to-clipboard for the install command. Nothing else needed.
document.querySelectorAll(".copybtn").forEach(function (btn) {
  btn.addEventListener("click", function () {
    var el = document.getElementById(btn.getAttribute("data-copy"));
    var text = el.textContent;
    navigator.clipboard.writeText(text).then(function () {
      btn.textContent = "copied";
      btn.classList.add("copied");
      setTimeout(function () {
        btn.textContent = "copy";
        btn.classList.remove("copied");
      }, 1600);
    });
  });
});
