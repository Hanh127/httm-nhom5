import {poll, renderAvailability, setText} from "./shared.js";

const install = document.querySelector("#install");
let prompt;
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  prompt = event;
  install.hidden = false;
});
install.addEventListener("click", async () => {
  if (!prompt) return;
  const event = prompt;
  prompt = undefined;
  install.hidden = true;
  await event.prompt();
});
if (window.isSecureContext && "serviceWorker" in navigator) {
  navigator.serviceWorker.register("/app/sw.js").catch((error) => console.error(error));
}

const clock = new Intl.DateTimeFormat("vi-VN", {timeStyle: "medium"});
poll("/api/status", (state) => {
  renderAvailability(state);
  setText(document.querySelector("#updated"), state?.online
    ? `Cập nhật lúc ${clock.format(new Date())}`
    : "Số chỗ trống sẽ hiện khi có kết nối.");
});
