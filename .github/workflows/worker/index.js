export default {
  async fetch(request, env) {
    const allowedOrigins = [
      "https://daecoderlover.github.io/Daelan-s-Downloadable-Items/",
      "http://localhost",
      "file://"
    ];
    const origin = request.headers.get("Origin") || "";
    const corsOrigin = allowedOrigins.some(o => origin.startsWith(o))
      ? origin
      : "https://daecoderlover.github.io/Daelan-s-Downloadable-Items/";

    const corsHeaders = {
      "Access-Control-Allow-Origin": corsOrigin,
      "Access-Control-Allow-Methods": "POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type"
    };

    if (request.method === "OPTIONS") {
      return new Response(null, { headers: corsHeaders });
    }

    if (request.method !== "POST") {
      return new Response(JSON.stringify({ error: "Method not allowed" }), {
        status: 405,
        headers: { ...corsHeaders, "Content-Type": "application/json" }
      });
    }

    try {
      const { fileName, base64Content } = await request.json();
      if (!fileName || !base64Content) {
        return new Response(JSON.stringify({ error: "Missing fileName or base64Content" }), {
          status: 400,
          headers: { ...corsHeaders, "Content-Type": "application/json" }
        });
      }

      const safeName = fileName.replace(/[^a-zA-Z0-9._-]/g, "_");
      const apiUrl = `https://github.com{safeName}`;

      let existingSha = null;
      const checkRes = await fetch(`${apiUrl}?ref=files_for_download`, {
        headers: {
          "Authorization": `Bearer ${env.GITHUB_TOKEN}`,
          "Accept": "application/vnd.github+json",
          "User-Agent": "Daelan-Upload-Worker"
        }
      });
      if (checkRes.ok) {
        const existingData = await checkRes.json();
        existingSha = existingData.sha;
      }

      const bodyPayload = {
        message: `Community upload: assets/${safeName} to files_for_download for safety review`,
        content: base64Content,
        branch: "files_for_download"
      };
      if (existingSha) bodyPayload.sha = existingSha;

      const putRes = await fetch(apiUrl, {
        method: "PUT",
        headers: {
          "Authorization": `Bearer ${env.GITHUB_TOKEN}`,
          "Accept": "application/vnd.github+json",
          "Content-Type": "application/json",
          "User-Agent": "Daelan-Upload-Worker"
        },
        body: JSON.stringify(bodyPayload)
      });

      const resultData = await putRes.json();
      if (!putRes.ok) {
        return new Response(JSON.stringify({ error: resultData.message || "GitHub API error" }), {
          status: putRes.status,
          headers: { ...corsHeaders, "Content-Type": "application/json" }
        });
      }

      return new Response(JSON.stringify({ ok: true, file: `assets/${safeName}` }), {
        status: 200,
        headers: { ...corsHeaders, "Content-Type": "application/json" }
      });
    } catch (err) {
      return new Response(JSON.stringify({ error: err.message }), {
        status: 500,
        headers: { ...corsHeaders, "Content-Type": "application/json" }
      });
    }
  }
};
