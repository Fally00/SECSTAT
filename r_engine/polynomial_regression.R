
if (!interactive()) {
  stdin_con <- file("stdin")
  open(stdin_con)
}

ask <- function(prompt) {
  if (interactive()) {
    trimws(readline(prompt))
  } else {
    cat(prompt)
    trimws(readLines(stdin_con, n = 1))
  }
}

ask_number <- function(prompt, default = NULL, min = -Inf, max = Inf, integer = FALSE) {
  repeat {
    ans <- ask(prompt)
    if (ans == "" && !is.null(default)) return(default)
    val <- suppressWarnings(as.numeric(ans))
    if (!is.na(val) && val >= min && val <= max && (!integer || val == round(val))) {
      return(val)
    }
    cat("  Invalid input. Please try again.\n")
  }
}

parse_numbers <- function(txt) {
  parts <- unlist(strsplit(txt, "[,;[:space:]]+"))
  parts <- parts[parts != ""]
  suppressWarnings(as.numeric(parts))
}

# ---------- 1. Get the data from the user ----------
cat("\n=== Polynomial Regression with Centered Terms ===\n\n")
cat("How do you want to provide the data?\n")
cat("  1) Read from a CSV file\n")
cat("  2) Type the values manually\n")
choice <- ask_number("Enter 1 or 2: ", min = 1, max = 2, integer = TRUE)

if (choice == 1) {
  repeat {
    path <- ask("Path to CSV file: ")
    path <- gsub("^[\"']|[\"']$", "", path)
    if (file.exists(path)) break
    cat("  File not found. Try again.\n")
  }
  raw <- read.csv(path, stringsAsFactors = FALSE)
  cat("\nColumns found:", paste(names(raw), collapse = ", "), "\n")

  repeat {
    xname <- ask("Name of the predictor (x) column: ")
    if (xname %in% names(raw)) break
    cat("  Column not found.\n")
  }
  repeat {
    yname <- ask("Name of the response (y) column: ")
    if (yname %in% names(raw)) break
    cat("  Column not found.\n")
  }
  dat <- data.frame(x = as.numeric(raw[[xname]]), y = as.numeric(raw[[yname]]))
} else {
  repeat {
    x <- parse_numbers(ask("Enter x values (separated by spaces or commas): "))
    y <- parse_numbers(ask("Enter y values (separated by spaces or commas): "))
    if (length(x) == length(y) && length(x) >= 4 && !anyNA(x) && !anyNA(y)) break
    cat("  x and y must be numeric, the same length, and have at least 4 points.\n")
  }
  xname <- "x"; yname <- "y"
  dat <- data.frame(x = x, y = y)
}

dat <- na.omit(dat)
n <- nrow(dat)
n_unique <- length(unique(dat$x))
cat(sprintf("\nUsing %d complete observations (%d unique x values).\n", n, n_unique))

# ---------- 2. Get the analysis settings ----------
max_possible <- min(n_unique - 1, n - 2)
if (max_possible < 1) stop("Not enough distinct data points to fit a polynomial.")

max_deg <- ask_number(
  sprintf("Highest candidate degree to compare (1 to %d, default %d): ",
          max_possible, min(6, max_possible)),
  default = min(6, max_possible), min = 1, max = max_possible, integer = TRUE
)

k_folds <- ask_number(
  sprintf("Number of cross-validation folds (2 to %d, default %d): ",
          n, min(5, n)),
  default = min(5, n), min = 2, max = n, integer = TRUE
)

crit_choice <- ask("Criterion to pick the best degree [cv / bic / aic] (default cv): ")
crit_choice <- tolower(crit_choice)
if (!crit_choice %in% c("cv", "bic", "aic")) crit_choice <- "cv"

# ---------- 3. Center the predictor ----------
x_mean <- mean(dat$x)
dat$xc <- dat$x - x_mean          # centered predictor
cat(sprintf("\nPredictor centered at mean(%s) = %.4f\n", xname, x_mean))

# ---------- 4. Fit helper & cross-validation ----------
# Centering is recomputed on each training fold to avoid information leakage.
cv_rmse <- function(d, degree, k, seed = 123) {
  set.seed(seed)
  folds <- sample(rep(1:k, length.out = nrow(d)))
  sq_err <- numeric(0)
  for (f in 1:k) {
    train <- d[folds != f, ]
    test  <- d[folds == f, ]
    if (length(unique(train$x)) <= degree) return(NA_real_)
    m <- mean(train$x)
    fit <- lm(y ~ poly(xc, degree, raw = TRUE),
              data = data.frame(y = train$y, xc = train$x - m))
    pred <- predict(fit, newdata = data.frame(xc = test$x - m))
    sq_err <- c(sq_err, (test$y - pred)^2)
  }
  sqrt(mean(sq_err))
}

# ---------- 5. Fit all candidate degrees ----------
models <- vector("list", max_deg)
results <- data.frame(
  Degree = 1:max_deg, R2 = NA, Adj_R2 = NA, RMSE = NA,
  AIC = NA, BIC = NA, CV_RMSE = NA
)

for (d in 1:max_deg) {
  fit <- lm(y ~ poly(xc, d, raw = TRUE), data = dat)
  models[[d]] <- fit
  s <- summary(fit)
  results[d, "R2"]      <- s$r.squared
  results[d, "Adj_R2"]  <- s$adj.r.squared
  results[d, "RMSE"]    <- sqrt(mean(residuals(fit)^2))
  results[d, "AIC"]     <- AIC(fit)
  results[d, "BIC"]     <- BIC(fit)
  results[d, "CV_RMSE"] <- cv_rmse(dat, d, k_folds)
}

cat("\n=== Model comparison ===\n")
print(round(results, 4), row.names = FALSE)

# ---------- 6. Choose the best degree ----------
best_deg <- switch(
  crit_choice,
  cv  = results$Degree[which.min(results$CV_RMSE)],
  bic = results$Degree[which.min(results$BIC)],
  aic = results$Degree[which.min(results$AIC)]
)
cat(sprintf("\nBest degree by %s: %d\n", toupper(crit_choice), best_deg))
cat(sprintf("  (lowest AIC: %d | lowest BIC: %d | lowest CV RMSE: %d | highest adj R2: %d)\n",
            results$Degree[which.min(results$AIC)],
            results$Degree[which.min(results$BIC)],
            results$Degree[which.min(results$CV_RMSE)],
            results$Degree[which.max(results$Adj_R2)]))

# Let the user override the choice
override <- ask(sprintf("Press Enter to use degree %d, or type another degree (1-%d): ",
                        best_deg, max_deg))
if (override != "") {
  ov <- suppressWarnings(as.integer(override))
  if (!is.na(ov) && ov >= 1 && ov <= max_deg) best_deg <- ov
}

final_fit <- models[[best_deg]]
cat(sprintf("\n=== Final model: degree %d (centered at %.4f) ===\n", best_deg, x_mean))
print(summary(final_fit))

cat("\nModel equation (in terms of xc = x - mean(x)):\n")
b <- coef(final_fit)
terms <- sprintf("%+.4f*xc^%d", b[-1], seq_len(best_deg))
cat(sprintf("  y = %.4f %s\n", b[1], paste(terms, collapse = " ")))

# ---------- 7. Plots ----------
x_grid <- seq(min(dat$x), max(dat$x), length.out = 300)
grid_df <- data.frame(xc = x_grid - x_mean)

op <- par(mfrow = c(2, 2), mar = c(4.5, 4.5, 3, 1))

# (a) Data with every candidate fit, best highlighted
cols <- rainbow(max_deg, end = 0.8)
plot(dat$x, dat$y, pch = 19, col = "grey30", xlab = xname, ylab = yname,
     main = "Candidate polynomial fits")
for (d in 1:max_deg) {
  lines(x_grid, predict(models[[d]], newdata = grid_df),
        col = cols[d], lwd = ifelse(d == best_deg, 3, 1),
        lty = ifelse(d == best_deg, 1, 2))
}
legend("topleft", legend = paste("deg", 1:max_deg), col = cols,
       lwd = ifelse(1:max_deg == best_deg, 3, 1), cex = 0.7, bty = "n")

# (b) Information criteria
plot(results$Degree, results$AIC, type = "b", pch = 19, col = "firebrick",
     xlab = "Degree", ylab = "AIC / BIC", main = "Information criteria",
     ylim = range(c(results$AIC, results$BIC)))
lines(results$Degree, results$BIC, type = "b", pch = 17, col = "steelblue")
legend("topright", legend = c("AIC", "BIC"), col = c("firebrick", "steelblue"),
       pch = c(19, 17), bty = "n")

# (c) Cross-validated error
plot(results$Degree, results$CV_RMSE, type = "b", pch = 19, col = "darkgreen",
     xlab = "Degree", ylab = paste0(k_folds, "-fold CV RMSE"),
     main = "Cross-validation error")
points(best_deg, results$CV_RMSE[best_deg], pch = 1, cex = 2, lwd = 2)

# (d) Residuals of final model
plot(fitted(final_fit), residuals(final_fit), pch = 19, col = "grey30",
     xlab = "Fitted values", ylab = "Residuals",
     main = sprintf("Residuals (degree %d)", best_deg))
abline(h = 0, lty = 2, col = "red")

par(op)

# ---------- 8. Optional predictions ----------
cat("\n")
repeat {
  ans <- ask("Enter x value(s) to predict (space/comma separated), or press Enter to finish: ")
  if (ans == "") break
  new_x <- parse_numbers(ans)
  if (anyNA(new_x) || length(new_x) == 0) {
    cat("  Invalid input.\n")
    next
  }
  pred <- predict(final_fit, newdata = data.frame(xc = new_x - x_mean),
                  interval = "prediction")
  out <- data.frame(x = new_x, fit = pred[, "fit"],
                    lower_95 = pred[, "lwr"], upper_95 = pred[, "upr"])
  print(round(out, 4), row.names = FALSE)
  if (any(new_x < min(dat$x) | new_x > max(dat$x))) {
    cat("  Warning: some values are outside the observed range (extrapolation is risky for polynomials).\n")
  }
}

cat("\nDone.\n")