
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

# Keep asking until the user types one allowed column name
ask_col <- function(prompt, choices) {
  repeat {
    ans <- make.names(trimws(ask(prompt)))
    if (ans %in% choices) return(ans)
    cat("  Not a valid choice. Options:", paste(choices, collapse = ", "), "\n")
  }
}

# Keep asking until the user types a list of allowed column names
ask_cols <- function(prompt, choices, min_n = 2) {
  repeat {
    raw <- strsplit(gsub("[,;]", " ", ask(prompt)), "\\s+")[[1]]
    ans <- unique(make.names(raw[raw != ""]))
    if (length(ans) >= min_n && all(ans %in% choices)) return(ans)
    cat("  Choose at least", min_n, "names from:", paste(choices, collapse = ", "), "\n")
  }
}

# ---------------------------------------------------------------------
# 1. Get the data from the user
# ---------------------------------------------------------------------
cat("\n=== MULTIPLE LINEAR REGRESSION ===\n")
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
  if (length(num_cols) < 3) stop("The file needs at least 3 numeric columns.")
  cat("\nNumeric columns found:", paste(num_cols, collapse = ", "), "\n")

  yvar  <- ask_col("Response variable (Y): ", num_cols)
  xvars <- ask_cols("Predictors (2 or more, separated by commas or spaces): ",
                    setdiff(num_cols, yvar), min_n = 2)

} else {
  # ---- Option 2: manual entry ----
  yname <- make.names(trimws(ask("Name of the response variable Y (e.g. price): ")))

  k <- 0
  while (is.na(k) || k < 2 || k != round(k)) {
    k <- suppressWarnings(as.integer(ask("How many predictors (2 or more)? ")))
  }

  cat("\nEnter values separated by spaces or commas.\n")
  y <- numeric(0)
  repeat {
    y <- parse_nums(ask(paste0("Values of ", yname, ": ")))
    if (!anyNA(y) && length(y) >= k + 2) break
    cat("  Need numeric values, at least", k + 2, "observations. Try again.\n")
  }
  n <- length(y)

  xnames <- character(0)
  xlist  <- list()
  for (i in seq_len(k)) {
    nm <- make.names(trimws(ask(paste0("\nName of predictor ", i, ": "))))
    while (nm %in% c(yname, xnames)) nm <- make.names(trimws(ask("  Name already used. Another name: ")))
    repeat {
      v <- parse_nums(ask(paste0("Values of ", nm, " (", n, " values): ")))
      if (!anyNA(v) && length(v) == n && length(unique(v)) > 1) break
      cat("  Need exactly", n, "numeric values that are not all identical. Try again.\n")
    }
    xnames <- c(xnames, nm)
    xlist[[nm]] <- v
  }

  df    <- data.frame(y, xlist, check.names = FALSE)
  names(df)[1] <- yname
  yvar  <- yname
  xvars <- xnames
}

# Confidence level
level <- suppressWarnings(as.numeric(ask("\nConfidence level (press Enter for 0.95): ")))
if (is.na(level) || level <= 0 || level >= 1) level <- 0.95

# Keep complete cases only
df <- df[complete.cases(df[, c(yvar, xvars)]), ]
cat("\nUsing", nrow(df), "observations and", length(xvars), "predictors.\n")
if (nrow(df) <= length(xvars) + 1) stop("Not enough observations for this many predictors.")

# ---------------------------------------------------------------------
# 2. Fit the model:  Y = b0 + b1*X1 + b2*X2 + ... + error
# ---------------------------------------------------------------------
model <- lm(reformulate(xvars, response = yvar), data = df)
s <- summary(model)

cat("\n=====================================================\n")
cat(" Model:", yvar, "~", paste(xvars, collapse = " + "), "\n")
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
# 6. Overall F-test (H0: all slope coefficients = 0)
# ---------------------------------------------------------------------
f   <- s$fstatistic
f_p <- pf(f["value"], f["numdf"], f["dendf"], lower.tail = FALSE)

cat("\n--- Overall F-test ---\n")
cat("F-statistic:", round(f["value"], 4),
    "on", f["numdf"], "and", f["dendf"], "df\n")
cat("p-value    :", format.pval(f_p, digits = 4), "\n")

cat("\n--- ANOVA table (sequential) ---\n")
print(anova(model))

cat("\nAIC:", round(AIC(model), 2), "\n")
cat("BIC:", round(BIC(model), 2), "\n")

# ---------------------------------------------------------------------
# 7. Multicollinearity check (VIF > 5-10 suggests a problem)
# ---------------------------------------------------------------------
# install.packages("car")   # uncomment if needed
if (requireNamespace("car", quietly = TRUE)) {
  cat("\n--- Variance Inflation Factors ---\n")
  print(car::vif(model))
}

# ---------------------------------------------------------------------
# 8. Diagnostic plots
# ---------------------------------------------------------------------
par(mfrow = c(2, 2))
plot(model)
par(mfrow = c(1, 1))

# ---------------------------------------------------------------------
# 9. Optional prediction for values entered by the user
# ---------------------------------------------------------------------
repeat {
  go <- tolower(trimws(ask("\nMake a prediction for new values? (y/n): ")))
  if (go != "y") break

  vals <- numeric(0)
  for (v in xvars) {
    num <- NA
    while (is.na(num)) num <- suppressWarnings(as.numeric(ask(paste0("  ", v, " = "))))
    vals[v] <- num
  }
  new_data <- as.data.frame(as.list(vals))

  cat("\nMean response (confidence interval):\n")
  print(predict(model, new_data, interval = "confidence", level = level))
  cat("Individual observation (prediction interval):\n")
  print(predict(model, new_data, interval = "prediction", level = level))
}

cat("\nDone.\n")
