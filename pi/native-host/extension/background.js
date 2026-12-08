const HOST = "tv.pitv.play";

function send(url) {
  chrome.runtime.sendNativeMessage(HOST, { url }, (reply) => {
    const ok = reply && reply.ok;
    chrome.action.setBadgeText({ text: ok ? "OK" : "!" });
    setTimeout(() => chrome.action.setBadgeText({ text: "" }), 2000);
  });
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({ id: "pitv-link", title: "Play link on TV", contexts: ["link"] });
  chrome.contextMenus.create({ id: "pitv-page", title: "Play page on TV", contexts: ["page"] });
});

chrome.contextMenus.onClicked.addListener((info) => send(info.linkUrl || info.pageUrl));
chrome.action.onClicked.addListener((tab) => tab.url && send(tab.url));
