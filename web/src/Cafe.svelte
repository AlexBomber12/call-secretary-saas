<script lang="ts">
  import { onMount } from "svelte";
  import Invite from "./Invite.svelte";
  import clip from "./cafe.webm";
  import { cinema } from "./cinema";
  import poster from "./cafe.jpg";
  let {
    locale,
    badge,
    close,
  }: { locale: "ru" | "it" | "en"; close: string; badge: string } = $props();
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
  <img fetchpriority="high" src={poster} alt="" />
  <video
    id="cafe"
    {poster}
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
    {#if badge}<small data-sandbox>{badge}</small>{/if}
    <h1>
      {cinema[locale].heading[0]}<br />{cinema[locale].heading[1]}<span>.</span>
    </h1>
    <p>{cinema[locale].lead}</p>
    {#if badge}<a href="#example">{cinema[locale].demo}　↓</a>{:else}
      <div class="choices">
        <Invite {locale} {close} /><a href="#example">{cinema[locale].demo} ↓</a
        >
      </div>
    {/if}
  </div>
  {#if !failed}
    <button
      type="button"
      aria-controls="cafe"
      aria-label={playing ? t[0] : t[1]}
      onclick={toggle}
      ><svg
        aria-hidden="true"
        width="18"
        height="18"
        viewBox="0 0 18 18"
        fill="currentColor"
      >
        {#if playing}<path d="M4 3h3v12H4zM11 3h3v12h-3z" />{:else}<path
            d="M4 2l12 7-12 7z"
          />{/if}
      </svg></button
    >
  {/if}
</div>

<style>
  .scene {
    position: relative;
    isolation: isolate;
    min-height: 100svh;
    display: flex;
    align-items: center;
    color: white;
    background: #142118;
    padding: 135px var(--pad) 95px;
  }
  img,
  video,
  .scene::after {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    z-index: -3;
  }
  video {
    z-index: -2;
  }
  .scene::after {
    content: "";
    z-index: -1;
    background:
      linear-gradient(90deg, #09130ed9, #0b160e66 52%, transparent 84%),
      linear-gradient(#0b190e77, transparent 30%, #06120c33);
  }
  small {
    font-size: 14px;
    color: #e3eddf;
  }
  h1 {
    font-size: clamp(54px, 7.2vw, 144px);
    font-weight: 550;
    letter-spacing: -0.069em;
    line-height: 1;
    margin: 18px 0 0;
  }
  span {
    color: #baff98;
  }
  p {
    font-size: clamp(17px, 1.43vw, 23px);
    line-height: 1.45;
    max-width: 26em;
    text-wrap: pretty;
    margin: 24px 0 0;
    font-weight: 450;
  }
  a,
  button {
    background: #0002;
    border-radius: 36px;
    border: 1px solid #ffffff99;
    cursor: pointer;
    color: inherit;
    font: inherit;
  }
  a {
    display: inline-block;
    text-decoration: none;
    padding: 14px 22px;
    margin-top: 30px;
    font-weight: 550;
  }
  button {
    display: grid;
    place-items: center;
    position: absolute;
    right: var(--pad);
    bottom: 32px;
    width: 46px;
    height: 46px;
  }
  a:hover,
  button:hover {
    background: #0007;
  }
  @media (max-width: 760px) {
    .scene {
      align-items: flex-end;
      padding: 154px var(--pad) 10svh;
    }
    img,
    video {
      object-position: 88% center;
    }
    .scene::after {
      background: linear-gradient(
        #10180999,
        transparent 25%,
        #101809aa 56%,
        #08130edb
      );
    }
    h1 {
      font-size: min(12vw, 70px);
    }
    .scene:lang(it) h1 {
      font-size: min(11vw, 66px);
    }
    p {
      font-size: 16px;
      margin-top: 16px;
    }
    a {
      margin-top: 20px;
      padding: 12px 16px;
      font-size: 14px;
    }
    button {
      bottom: 10svh;
    }
  }
  .choices {
    display: flex;
    align-items: center;
    gap: 12px 18px;
    flex-wrap: wrap;
    margin-top: 24px;
    padding-right: 60px;
  }
  .choices a {
    margin: 0;
    display: inline-flex;
    align-items: center;
    min-height: 44px;
    font-size: 15px;
    padding: 0 4px;
    background: none;
    border: none;
    text-decoration: underline;
    text-underline-offset: 5px;
  }
  @media (max-width: 760px) {
    .choices {
      margin-top: 16px;
      gap: 6px 12px;
    }
    .choices a {
      font-size: 14px;
    }
  }
</style>
