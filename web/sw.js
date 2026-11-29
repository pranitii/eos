// Shows Eos notifications. Clicking one brings Eos back to the front.
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil((async () => {
    const pages = await clients.matchAll({ type: "window", includeUncontrolled: true });
    const home = pages.find((p) => new URL(p.url).pathname === "/");
    return home ? home.focus() : clients.openWindow("/");
  })());
});
