<script lang="ts">
  import { onMount } from "svelte";
  import clip from "./cafe.webm";
  import poster from "./cafe.jpg";
  let { locale, badge }: { locale: "ru" | "it" | "en"; badge: string } =
    $props();
  const copy = {
    ru: ["Алло,", "это Лея.", "Пауза", "Воспроизвести видео"],
    it: ["Pronto,", "sono Lea.", "Pausa", "Riproduci video"],
    en: ["Hello,", "it’s Lea.", "Pause", "Play video"],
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
    <h1>{t[0]}<br /><em>{t[1]}</em></h1>
  </div>
  {#if !failed}
    <button
      type="button"
      aria-controls="cafe"
      aria-label={playing ? t[2] : t[3]}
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
    aspect-ratio: 1.55;
  }
  video,
  img,
  .scene:after {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: 72% 45%;
    z-index: -2;
  }
  .scene:after {
    content: "";
    z-index: -1;
    background:
      linear-gradient(90deg, #120e07aa, transparent 71%),
      linear-gradient(0deg, #130e058c, transparent 46%);
  }
  .caption {
    position: absolute;
    left: 6%;
    bottom: 9%;
  }
  h1 {
    font:
      normal clamp(48px, 6.6vw, 92px)/0.95 Georgia,
      serif;
    letter-spacing: -0.05em;
    margin: 16px 0 0;
  }
  em {
    color: #ffdaa4;
  }
  small {
    font: 600 12px system-ui;
    letter-spacing: 0.08em;
    text-transform: uppercase;
  }
  button {
    position: absolute;
    top: 14px;
    left: 6%;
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
      font-size: clamp(44px, 11vw, 70px);
    }
    .scene {
      aspect-ratio: 1.48;
    }
  }
</style>
