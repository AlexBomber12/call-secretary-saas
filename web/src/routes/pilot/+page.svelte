<script lang="ts">
  import "../../type.css";
  import Fleet from "./Fleet.svelte";
  let editing = $state(false);
  import Flower from "../../Flower.svelte";
  import { onMount } from "svelte";
  type State = {
    revision: number;
    requested: boolean;
    status: string;
    voice: boolean;
    inbound?: boolean;
    continuous?: boolean;
    assigned?: boolean;
    verification?: boolean;
    conflict?: boolean;
    assignment?: string;
    carrier?: string;
    ingress?: string;
  };
  let line = $state<State | null>(null);
  let routes = $state<State[]>([]);
  let ticket = $state(""),
    busy = $state(false),
    error = $state(""),
    confirm = $state(false),
    pending = $state(false);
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
      routes = [];
      line = null;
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
  let telegram = $state("проверяем…");
  let nextCheck = 0;
  async function notifications() {
    try {
      const t = await send("telegram/status");
      telegram =
        !t.available || (t.linked && !t.current)
          ? "недоступен"
          : !t.linked
            ? "не подключён"
            : t.delivery === "unknown"
              ? "доставка не подтверждена"
              : t.delivery === "blocked"
                ? "доставка заблокирована"
                : t.full
                  ? "полный отчёт"
                  : "только уведомление";
    } catch {
      telegram = "нет данных";
    }
  }
  async function refresh() {
    if (pending || busy || confirm || editing) return;
    pending = true;
    try {
      const data = await send("admin/pilot");
      routes = data?.routes ?? [];
      line = routes.length
        ? (routes.find((r) => r.assignment === line?.assignment) ?? routes[0])
        : data;
      if (line?.continuous && !line.assignment && Date.now() >= nextCheck) {
        nextCheck = Date.now() + 30000;
        void notifications();
      }
    } catch {
      routes = routes.map((r) => ({ ...r, status: "unknown", voice: false }));
      if (line) line = { ...line, status: "unknown", voice: false };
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
        routes = [];
        line = null;
      } else if (line) {
        await send("admin/pilot", {
          action,
          revision: line.revision,
          assignment: line.assignment,
        });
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

<svelte:head><title>hellofor.me · АТС</title></svelte:head>
<main>
  <header>
    <div class="mark"><Flower /></div>
    {#if import.meta.env.VITE_SERVER_SITE === "1"}<a
        data-sveltekit-reload
        href="/admin">hellofor.me</a
      >{:else}hellofor.me{/if}
    <span
      >{line?.assignment
        ? "Входящие"
        : line?.continuous
          ? "Ehiweb · постоянный режим"
          : "АТС"}</span
    >
  </header>
  <h1>Телефонная линия</h1>
  {#if line}
    {#if routes.length}
      <fieldset disabled={busy || confirm || editing}>
        <legend>Оператор и линия</legend>
        {#each routes as item (item.assignment)}
          <label>
            <input
              type="radio"
              name="line"
              checked={item.assignment === line.assignment}
              onchange={() => {
                line = item;
                error = "";
              }}
            />
            <strong>{item.carrier} · {item.ingress}</strong>
            <span>{labels[item.status] ?? labels.unknown}</span>
          </label>
        {/each}
      </fieldset>
    {/if}
    {#if editing && line.assignment}
      <Fleet
        assignment={line.assignment}
        close={() => {
          editing = false;
          void refresh();
        }}
      />
    {:else}
      <section>
        {#if line.assignment}<strong>{line.carrier} · {line.ingress}</strong
          >{/if}
        <h2 aria-live="polite">
          {line.continuous
            ? line.status === "off"
              ? "Входящие выключены"
              : (labels[line.status] ?? labels.unknown)
            : line.inbound
              ? "Входящие звонки"
              : "Ehiweb"}
        </h2>
        {#if !line.continuous}
          <p aria-live="polite">{labels[line.status] ?? labels.unknown}</p>
        {/if}
        <p>
          Голосовая служба · {line.voice ? "на связи" : "нет сигнала"}<br />
          {#if line.assignment}
            Версия команды · {line.revision}
          {:else if line.continuous}
            Мой Telegram · {telegram}
          {:else}Версия команды · {line.revision}{/if}
        </p>
        <p>
          {#if line.inbound}
            {#if line.conflict}
              Проверьте оператора в настройках линии. {line.requested
                ? "Отключите входящие до исправления."
                : "Включение временно недоступно."}
            {:else if line.verification}
              Ожидаем две проверки владельца. До подтверждения доступен только
              ввод цифр. Ассистент не слушает разговор.
            {:else if line.continuous && line.assigned === false}
              Проверьте назначение линии и настройки ассистента.
            {:else if line.continuous && line.requested && ["failed", "blocked"].includes(line.status)}
              Отключите входящие и проверьте настройки перед повторным запуском.
            {:else if line.continuous && !line.requested && line.status === "off"}
              Линия останется выключенной до вашего подтверждения. Отчёты
              сохраняются в кабинете.
            {:else if line.requested && line.status === "registered" && line.voice}
              Ассистент принимает звонки. {#if line.continuous}После перезапуска
                линия подключится автоматически.{:else}Результаты видит владелец
                линии.{/if}
            {:else if !line.requested && line.status === "pending"}
              Новые звонки закрыты. Ждём завершения разговора и остановки АТС.
            {:else}
              Выделенная линия. Только входящие. Разговоры и отчёты расходуют
              средства API.
            {/if}
          {:else}
            Статус относится к локальной АТС. Снятие регистрации у оператора
            проверяется отдельно. Входящие вызовы отклоняются. Исходящие вызовы
            и платные модели отключены.
          {/if}
        </p>
        {#if confirm}
          <p>
            {#if line.inbound}
              {line.requested
                ? "Закрыть приём и дождаться окончания текущего звонка?"
                : line.verification
                  ? "Включить проверку номера? После двух подтверждений ассистент начнёт отвечать с оплатой через API."
                  : "Разрешить ассистенту отвечать на этой линии с оплатой через API?"}
            {:else}
              {line.requested
                ? "Остановить выделенную АТС и снять регистрацию?"
                : "Запустить регистрацию на выделенной линии?"}
            {/if}
          </p>
          <button
            disabled={busy}
            onclick={() =>
              submit(
                line?.requested
                  ? "rollback"
                  : line?.inbound
                    ? "receive"
                    : "start",
              )}>Подтвердить</button
          >
          <button class="sub" onclick={() => (confirm = false)}>Отмена</button>
        {:else}
          <button
            disabled={busy ||
              pending ||
              (!line.requested &&
                (!line.voice ||
                  line.assigned === false ||
                  line.status !== "off"))}
            onclick={() => (confirm = true)}
            >{line.inbound
              ? line.requested
                ? "Отключить входящие"
                : "Включить входящие"
              : line.requested
                ? "Откатить"
                : "Запустить АТС"}</button
          >
          {#if line.assignment && !line.conflict}
            <button
              class="sub"
              disabled={busy || confirm}
              onclick={() => {
                editing = true;
                error = "";
              }}>Настроить линию</button
            >
          {/if}
          <button
            class="sub"
            disabled={busy || pending}
            onclick={() => submit("logout")}>Выйти</button
          >
        {/if}
      </section>
    {/if}
  {:else if import.meta.env.VITE_SERVER_SITE === "1"}
    <a data-sveltekit-reload href="/admin">Войти в hellofor.me</a>
  {:else}
    <form
      onsubmit={(event) => {
        event.preventDefault();
        void submit("login");
      }}
    >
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
    background: #f8faf7;
    color: #262720;
    font:
      17px/1.5 Onest,
      system-ui;
  }
  main {
    width: min(90%, 720px);
    margin: 7vh auto;
  }
  header {
    display: flex;
    justify-content: flex-start;
    font-weight: 700;
    color: #fff3df;
    background: #142118;
    padding: 1rem;
    gap: 10px;
    flex-wrap: wrap;
    border-bottom: 1px solid;
    padding-bottom: 1rem;
  }
  header span {
    color: #baff98;
  }
  header a {
    color: inherit;
    text-decoration: none;
  }
  .mark {
    display: flex;
    color: #baff98;
    margin-right: 6px;
  }
  header span {
    font-size: 0.9rem;
    margin-left: auto;
  }
  span,
  [role="alert"] {
    color: #245937;
  }
  h1,
  h2 {
    font:
      normal clamp(2.4rem, 8vw, 5rem)/1 Onest,
      system-ui;
    letter-spacing: -0.035em;
  }
  h2 {
    font-size: 2rem;
    margin: 0;
  }
  fieldset {
    border: 0;
    padding: 0;
    margin: 0 0 1.5rem;
    min-inline-size: 0;
  }
  legend {
    margin-bottom: 0.6rem;
  }
  fieldset label {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    gap: 0.25rem 0.8rem;
    padding: 0.85rem;
    cursor: pointer;
    overflow-wrap: anywhere;
    border-top: 1px solid #9db9a4;
  }
  fieldset label:has(:checked) {
    background: #e2f4dc;
  }
  fieldset label:focus-within {
    outline: 2px solid #195734;
  }
  fieldset input {
    grid-row: span 2;
    width: 1.25rem;
    margin: auto;
    accent-color: #195734;
  }
  form,
  section {
    border-top: 5px solid #195734;
    padding: clamp(16px, 4vw, 40px);
    background: white;
    overflow-wrap: anywhere;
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
    background: #163622;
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
