document.getElementById("login-form").addEventListener("submit", async (event) => {
            event.preventDefault();

            const userId = document.getElementById("user_id").value;
            const password = document.getElementById("password").value;
            const errorMessage = document.getElementById("error-message");

            errorMessage.textContent = "";

            try {
                const response = await fetch("/login", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRF-Token": document.getElementById("csrf_token").value
                    },
                    body: JSON.stringify({
                        user_id: userId,
                        password: password
                    })
                });

                if (!response.ok) {
                    errorMessage.textContent = "Invalid user ID or password.";
                    return;
                }

                window.location.href = "/knowledge";
            } catch {
                errorMessage.textContent = "Unable to connect. Please try again.";
            }
        });
