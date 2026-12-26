<script lang="ts">
  import Home from "../+page.svelte";
  import type { PageData } from "./$types";
  let { data }: { data: PageData } = $props();
</script>

<Home initial={data.lang} />
