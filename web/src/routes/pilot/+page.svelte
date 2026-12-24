<script lang="ts">
  import { onMount } from "svelte";
  type State = {
    revision: number;
    requested: boolean;
    status: string;
    voice: boolean;
  };
  let state: State | null = null;
  let ticket = "",
    busy = false,
    error = "",
    confirm = false,
    pending = false;
  const labels: Record<string, string> = {
    registered: "Регистрация подтверждена",
    off: "АТС выключена",
    pending: "Команда принята",
    starting: "Ожидание регистрации",
    failed: "Регистрация не удалась",
    blocked: "Требуется откат",
    unknown: "Нет свежих данных",
  };
  async function send(path: string, body?: object) {
    const res = await fetch("/api/v1/" + path, {
      method: body ? "POST" : "GET",
      headers: { "x-csrf": "1", "content-type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(6000),
    });
    if (res.status === 401) {
      state = null;
      confirm = false;
      return null;
    }
    if (!res.ok)
      throw new Error(
        res.status === 409
          ? "Состояние изменилось. Проверьте его снова."
          : res.status === 403
            ? "Проверьте одноразовый код доступа."
            : "Сервис недоступен. Проверьте состояние АТС.",
      );
    return res.json();
  }
  async function refresh() {
    if (pending || busy || confirm) return;
    pending = true;
    try {
      state = await send("admin/pilot");
    } catch {
      if (state) state = { ...state, status: "unknown", voice: false };
      error = "Не удалось обновить состояние.";
    } finally {
      pending = false;
    }
  }
  async function submit(action: string) {
    if (busy || pending) return;
    busy = true;
    error = "";
    confirm = false;
    try {
      if (action === "login") {
        await send("operator/login", { ticket });
      } else if (action === "logout") {
        await send("logout", {});
        state = null;
      } else if (state) {
        await send("admin/pilot", { action, revision: state.revision });
      }
    } catch (e) {
      error = e instanceof Error ? e.message : "Ошибка связи";
    } finally {
      ticket = "";
      busy = false;
      await refresh();
    }
  }
  onMount(() => {
    void refresh();
    const timer = setInterval(refresh, 2000);
    return () => clearInterval(timer);
  });
</script>

<svelte:head><title>Local Call · АТС</title></svelte:head>
<main>
  <header>Local Call <span>01 / Пилот</span></header>
  <h1>Телефонная линия</h1>
  {#if state}
    <section>
      <h2>Ehiweb</h2>
      <p aria-live="polite">{labels[state.status] ?? labels.unknown}</p>
      <p>
        Голосовая служба · {state.voice ? "на связи" : "нет сигнала"}<br
        />Версия команды · {state.revision}
      </p>
      <p>
        Статус относится к локальной АТС. Снятие регистрации у оператора
        проверяется отдельно. Входящие вызовы отклоняются. Исходящие вызовы и
        платные модели отключены.
      </p>
      {#if confirm}
        <p>
          {state.requested
            ? "Остановить выделенную АТС и снять регистрацию?"
            : "Запустить регистрацию на выделенной линии?"}
        </p>
        <button
          disabled={busy}
          on:click={() => submit(state?.requested ? "rollback" : "start")}
          >Подтвердить</button
        >
        <button class="sub" on:click={() => (confirm = false)}>Отмена</button>
      {:else}
        <button
          disabled={busy ||
            pending ||
            (!state.requested && (!state.voice || state.status !== "off"))}
          on:click={() => (confirm = true)}
          >{state.requested ? "Откатить" : "Запустить АТС"}</button
        >
        <button
          class="sub"
          disabled={busy || pending}
          on:click={() => submit("logout")}>Выйти</button
        >
      {/if}
    </section>
  {:else}
    <form on:submit|preventDefault={() => submit("login")}>
      <label
        >Одноразовый код оператора<input
          type="password"
          maxlength="64"
          required
          autocomplete="off"
          bind:value={ticket}
        /></label
      >
      <button disabled={busy || pending || !ticket}>Войти</button>
    </form>
  {/if}
  {#if error}<p role="alert">{error}</p>{/if}
</main>

<style>
  :global(body) {
    margin: 0;
    background: #f7f3e9;
    color: #262720;
    font: 17px/1.5 system-ui;
  }
  main {
    width: min(90%, 720px);
    margin: 7vh auto;
  }
  header {
    display: flex;
    justify-content: space-between;
    font-weight: 700;
    border-bottom: 1px solid;
    padding-bottom: 1rem;
  }
  span,
  [role="alert"] {
    color: #a23822;
  }
  h1,
  h2 {
    font: normal clamp(2.4rem, 8vw, 5rem)/1 Georgia;
    letter-spacing: -0.05em;
  }
  h2 {
    font-size: 2rem;
    margin: 0;
  }
  form,
  section {
    border-top: 5px solid #aa3920;
    padding: 2rem 0;
  }
  input {
    display: block;
    font: inherit;
    width: 100%;
    box-sizing: border-box;
    padding: 0.75rem;
    margin: 0.5rem 0 1rem;
  }
  button {
    border: 0;
    background: #a53218;
    color: white;
    border-radius: 2rem;
    padding: 0.8rem 1.4rem;
    font: inherit;
    cursor: pointer;
  }
  .sub {
    background: transparent;
    color: inherit;
  }
  button:disabled {
    opacity: 0.5;
    cursor: default;
  }
</style>
