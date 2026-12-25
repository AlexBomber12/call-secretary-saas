<script lang="ts">
  import { onMount } from "svelte";
  import clip from "./cafe.webm";
  import { cinema } from "./cinema";
  import poster from "./cafe.jpg";
  let { locale, badge }: { locale: "ru" | "it" | "en"; badge: string } =
    $props();
  const copy = {
    ru: ["Пауза", "Воспроизвести видео"],
    it: ["Pausa", "Riproduci video"],
    en: ["Pause", "Play video"],
  };
  let t = $derived(copy[locale]);
  let video: HTMLVideoElement;
  let playing = $state(false);
  let failed = $state(false);
  function toggle() {
    if (!video.paused) {
      video.pause();
      return;
    }
    if (!video.hasAttribute("src")) video.src = clip;
    video.play().catch(() => {
      playing = false;
    });
  }
  onMount(() => {
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const stop = () => {
      if (reduced.matches) video.pause();
    };
    reduced.addEventListener("change", stop);
    if (!reduced.matches) toggle();
    return () => reduced.removeEventListener("change", stop);
  });
</script>

<div class="scene">
  <img src={poster} alt="" />
  <video
    id="cafe"
    bind:this={video}
    hidden={failed}
    muted
    playsinline
    loop
    preload="none"
    aria-hidden="true"
    onplaying={() => (playing = true)}
    onpause={() => (playing = false)}
    onerror={() => (failed = true)}
  ></video>
  <div class="caption">
    <small>● {badge}</small>
    <h1>
      {cinema[locale].heading[0]}<br /><em>{cinema[locale].heading[1]}</em>
    </h1>
    <p>{cinema[locale].lead}</p>
    <a href="#example">{cinema[locale].demo}　→</a>
  </div>
  {#if !failed}
    <button
      type="button"
      aria-controls="cafe"
      aria-label={playing ? t[0] : t[1]}
      onclick={toggle}>{playing ? "Ⅱ" : "▶"}</button
    >
  {/if}
</div>

<style>
  .scene {
    position: relative;
    isolation: isolate;
    overflow: hidden;
    background: #251c15;
    color: #fff9ed;
    display: flex;
    align-items: center;
    min-height: clamp(548px, 46vw, 810px);
  }
  video,
  img,
  .scene:after {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: 50% 45%;
    z-index: -2;
  }
  .scene:after {
    content: "";
    z-index: -1;
    background:
      linear-gradient(90deg, #120e09d9, #140e0766 49%, transparent 76%),
      linear-gradient(0deg, #130e058c, transparent 46%);
  }
  .caption {
    margin: 5% 7%;
    width: 58%;
  }
  h1 {
    font:
      normal clamp(64px, 7vw, 144px)/1.01 Georgia,
      serif;
    letter-spacing: -0.05em;
    margin: 26px 0;
  }
  em {
    color: #ffdaa4;
  }
  small {
    font: 600 12px system-ui;
    letter-spacing: 0.08em;
    text-transform: uppercase;
  }
  p {
    font-size: clamp(18px, 1.35vw, 25px);
    max-width: 25em;
    line-height: 1.55;
    margin-bottom: 32px;
  }
  a {
    display: inline-block;
    font-size: 16px;
    line-height: 1.3;
    font-weight: 600;
    background: #b83418;
    color: white;
    border-radius: 32px;
    text-decoration: none;
    padding: 16px 25px;
  }
  a:hover {
    background: #972810;
  }
  a:focus-visible {
    outline: 3px solid white;
    outline-offset: 4px;
  }
  button {
    position: absolute;
    bottom: 32px;
    right: 5%;
    border: 1px solid #fff9eb99;
    border-radius: 50%;
    background: #181308bb;
    color: white;
    cursor: pointer;
    width: 44px;
    height: 44px;
    font: 18px Arial;
  }
  button:focus-visible {
    outline: 3px solid white;
    outline-offset: 3px;
  }
  @media (max-width: 720px) {
    h1 {
      font-size: clamp(37px, 11.8vw, 76px);
      margin: 14px 0;
    }
    .scene {
      display: block;
      min-height: 0;
      background: #201b13;
    }
    img,
    video {
      height: clamp(390px, 105vw, 610px);
      object-position: 94% 50%;
    }
    .scene:after {
      background: linear-gradient(
        180deg,
        transparent 23%,
        #201b13cf 51%,
        #201b13 76%
      );
    }
    .caption {
      width: auto;
      margin: 0;
      padding: clamp(215px, 58vw, 350px) 6% 33px;
    }
    small {
      font-size: 11px;
    }
    p {
      font-size: 16px;
      margin: 0 0 23px;
    }
    button {
      bottom: auto;
      top: 15px;
      right: 16px;
    }
  }
</style>
