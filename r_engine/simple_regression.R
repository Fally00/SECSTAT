
if (interactive()) {
  ask <- function(prompt) readline(prompt)
} else {
  .con <- file("stdin"); open(.con)
  ask <- function(prompt) {
    cat(prompt)
    out <- readLines(.con, n = 1)
    if (length(out) == 0) stop("No input available.")
    out
  }
}

# Turn "1, 2.5  3; 4" into c(1, 2.5, 3, 4)
parse_nums <- function(s) {
  parts <- strsplit(trimws(gsub("[,;]", " ", s)), "\\s+")[[1]]
  suppressWarnings(as.numeric(parts[parts != ""]))
}

# Keep asking until the user types one of the allowed column names
ask_col <- function(prompt, choices) {
  repeat {
    ans <- make.names(trimws(ask(prompt)))
    if (ans %in% choices) return(ans)
    cat("  Not a valid choice. Options:", paste(choices, collapse = ", "), "\n")
  }
}

# ---------------------------------------------------------------------
# 1. Get the data from the user
# ---------------------------------------------------------------------
cat("\n=== SIMPLE LINEAR REGRESSION ===\n")
cat("How do you want to enter your data?\n")
cat("  1 = Load a CSV file\n")
cat("  2 = Type the values manually\n")

choice <- ""
while (!choice %in% c("1", "2")) choice <- trimws(ask("Enter 1 or 2: "))

if (choice == "1") {
  # ---- Option 1: CSV file ----
  path <- trimws(ask("Path to CSV file (press Enter to browse): "))
  path <- gsub("^[\"']|[\"']$", "", path)          # remove surrounding quotes
  if (path == "") {
    if (interactive()) path <- file.choose() else stop("No file path given.")
  }
  df <- read.csv(path, stringsAsFactors = FALSE)

  num_cols <- names(df)[sapply(df, is.numeric)]
  if (length(num_cols) < 2) stop("The file needs at least 2 numeric columns.")
  cat("\nNumeric columns found:", paste(num_cols, collapse = ", "), "\n")

  yvar <- ask_col("Response variable (Y): ", num_cols)
  xvar <- ask_col("Predictor variable (X): ", setdiff(num_cols, yvar))

} else {
  # ---- Option 2: manual entry ----
  yname <- make.names(trimws(ask("Name of the response variable Y (e.g. sales): ")))
  xname <- make.names(trimws(ask("Name of the predictor variable X (e.g. ads): ")))
  if (yname == xname) xname <- paste0(xname, "_x")

  repeat {
    cat("\nEnter values separated by spaces or commas.\n")
    x <- parse_nums(ask(paste0("Values of ", xname, ": ")))
    y <- parse_nums(ask(paste0("Values of ", yname, ": ")))

    if (anyNA(x) || anyNA(y))      { cat("  Non-numeric value found. Try again.\n"); next }
    if (length(x) != length(y))    { cat("  X and Y must have the same number of values. Try again.\n"); next }
    if (length(x) < 3)             { cat("  Need at least 3 observations. Try again.\n"); next }
    if (length(unique(x)) < 2)     { cat("  X must vary. Try again.\n"); next }
    break
  }
  df <- setNames(data.frame(x, y), c(xname, yname))
  xvar <- xname
  yvar <- yname
}

# Confidence level
level <- suppressWarnings(as.numeric(ask("\nConfidence level (press Enter for 0.95): ")))
if (is.na(level) || level <= 0 || level >= 1) level <- 0.95

# Keep complete cases only
df <- df[complete.cases(df[, c(yvar, xvar)]), ]
cat("\nUsing", nrow(df), "observations.\n")

# ---------------------------------------------------------------------
# 2. Fit the model:  Y = b0 + b1 * X + error
# ---------------------------------------------------------------------
model <- lm(reformulate(xvar, response = yvar), data = df)
s <- summary(model)

cat("\n=====================================================\n")
cat(" Model:", yvar, "~", xvar, "\n")
cat("=====================================================\n")
print(s)

# ---------------------------------------------------------------------
# 3. Coefficients, standard errors, t-values, p-values
# ---------------------------------------------------------------------
cat("\n--- Coefficients ---\n")
print(round(s$coefficients, 4))

# ---------------------------------------------------------------------
# 4. Confidence intervals
# ---------------------------------------------------------------------
cat("\n--- ", level * 100, "% Confidence intervals ---\n", sep = "")
print(round(confint(model, level = level), 4))

# ---------------------------------------------------------------------
# 5. R-squared and adjusted R-squared
# ---------------------------------------------------------------------
cat("\n--- Model fit ---\n")
cat("R-squared          :", round(s$r.squared, 4), "\n")
cat("Adjusted R-squared :", round(s$adj.r.squared, 4), "\n")
cat("Residual std. error:", round(s$sigma, 4), "on", s$df[2], "df\n")

# ---------------------------------------------------------------------
# 6. F-test (H0: slope = 0)
# ---------------------------------------------------------------------
f   <- s$fstatistic
f_p <- pf(f["value"], f["numdf"], f["dendf"], lower.tail = FALSE)

cat("\n--- F-test ---\n")
cat("F-statistic:", round(f["value"], 4),
    "on", f["numdf"], "and", f["dendf"], "df\n")
cat("p-value    :", format.pval(f_p, digits = 4), "\n")

cat("\n--- ANOVA table ---\n")
print(anova(model))

# ---------------------------------------------------------------------
# 7. Plots (regression line + confidence band, then diagnostics)
# ---------------------------------------------------------------------
plot(df[[xvar]], df[[yvar]], pch = 19, col = "steelblue",
     xlab = xvar, ylab = yvar,
     main = paste("Simple Linear Regression:", yvar, "~", xvar))
abline(model, col = "red", lwd = 2)

grid_x <- setNames(data.frame(seq(min(df[[xvar]]), max(df[[xvar]]), length.out = 100)), xvar)
band   <- predict(model, grid_x, interval = "confidence", level = level)
lines(grid_x[[xvar]], band[, "lwr"], lty = 2, col = "red")
lines(grid_x[[xvar]], band[, "upr"], lty = 2, col = "red")

par(mfrow = c(2, 2))
plot(model)
par(mfrow = c(1, 1))

# ---------------------------------------------------------------------
# 8. Optional prediction for a value entered by the user
# ---------------------------------------------------------------------
repeat {
  val <- trimws(ask(paste0("\nEnter a value of ", xvar, " to predict ", yvar,
                           " (press Enter to finish): ")))
  if (val == "") break
  v <- suppressWarnings(as.numeric(val))
  if (is.na(v)) { cat("  Not a number.\n"); next }

  new_data <- setNames(data.frame(v), xvar)
  cat("\nMean response (confidence interval):\n")
  print(predict(model, new_data, interval = "confidence", level = level))
  cat("Individual observation (prediction interval):\n")
  print(predict(model, new_data, interval = "prediction", level = level))
}

cat("\nDone.\n")
