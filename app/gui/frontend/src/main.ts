import { mount } from "svelte";
import "./app.css";
import App from "./App.svelte";

// WebKitGTK draws some effects very slowly: app.css turns them off there.
if (/Linux(?!.*Chrome)/.test(navigator.userAgent)) document.documentElement.classList.add("linux");

export default mount(App, { target: document.getElementById("app")! });
