fetch("/health", { headers: { "Accept": "application/json" } })
  .then((response) => {
    if (!response.ok) throw new Error("health_check_failed");
    return response.json();
  })
  .then((data) => {
    document.getElementById("status").textContent =
      data.status === "ok" ? "متاحة" : "غير متاحة";
  })
  .catch(() => {
    document.getElementById("status").textContent = "تعذر الاتصال";
  });
