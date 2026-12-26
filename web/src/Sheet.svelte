<script lang="ts">
  import type { Snippet } from "svelte";
  let {
    children,
    title,
    close,
    dismiss,
  }: { children: Snippet; title: string; close: string; dismiss: () => void } =
    $props();
  function present(el: HTMLDialogElement) {
    el.showModal();
    return () => el.close();
  }
</script>

<dialog {@attach present} aria-label={title} onclose={dismiss}>
  <button
    type="button"
    class="dismiss"
    aria-label={close}
    onclick={(e) => e.currentTarget.closest("dialog")?.close()}>×</button
  >
  {@render children()}
</dialog>

<style>
  dialog {
    border: none;
    background: white;
    color: #142118;
    width: min(460px, 94%);
    max-width: 100%;
    padding: 38px 30px 26px;
    border-radius: 26px;
    overflow-wrap: anywhere;
    max-height: 90dvh;
  }
  dialog::backdrop {
    background: #0b190e80;
    backdrop-filter: blur(8px);
  }
  .dismiss {
    font:
      24px/1 Onest,
      sans-serif;
    position: absolute;
    right: 10px;
    top: 10px;
    width: 36px;
    height: 36px;
    cursor: pointer;
    background: #eff4ed;
    border: none;
    color: inherit;
    border-radius: 100%;
  }
  @media (max-width: 600px) {
    dialog {
      margin: auto 0 0;
      width: 100%;
      padding: 44px 20px max(24px, env(safe-area-inset-bottom));
      border-radius: 24px 24px 0 0;
    }
  }
</style>
