
args      <- commandArgs(trailingOnly = TRUE)
DEMO_MODE <- "--demo" %in% args

stdin_con <- NULL
if (!interactive() && !DEMO_MODE) {
  stdin_con <- file("stdin")
  open(stdin_con)
}

# Ask the user a question; return `default` if they just press Enter.
ask <- function(msg, default = "") {
  if (DEMO_MODE) {
    cat(msg, "[demo -> ", default, "]\n", sep = "")
    return(default)
  }
  cat(msg)
  ans <- if (interactive()) readline() else readLines(stdin_con, n = 1)
  if (length(ans) == 0) stop("No input available.")
  ans <- trimws(ans)
  if (ans == "") default else ans
}

ask_number <- function(msg, default, min_val = -Inf, max_val = Inf) {
  repeat {
    ans <- suppressWarnings(as.numeric(ask(msg, as.character(default))))
    if (!is.na(ans) && ans >= min_val && ans <= max_val) return(ans)
    cat("  Please enter a number between", min_val, "and", max_val, "\n")
  }
}

line <- function(ch = "=", n = 72) cat(strrep(ch, n), "\n", sep = "")
header <- function(txt) { cat("\n"); line(); cat(txt, "\n"); line() }

# ---------------------------- Built-in examples ------------------------------
examples <- list(
  "1" = list(name = "mtcars", data = mtcars, y = "mpg",
             models = c("wt", "wt + hp", "wt + hp + qsec",
                        "wt + hp + qsec + disp + drat")),
  "2" = list(name = "airquality", data = airquality, y = "Ozone",
             models = c("Temp", "Temp + Wind", "Temp + Wind + Solar.R",
                        "Temp + Wind + Solar.R + I(Temp^2)")),
  "3" = list(name = "iris", data = iris, y = "Sepal.Length",
             models = c("Petal.Length", "Petal.Length + Species",
                        "Petal.Length * Species",
                        "Petal.Length + Petal.Width + Species"))
)

# ---------------------------- Step 1: load data ------------------------------
header("MODEL COMPARISON TOOL")
cat("Choose a dataset:\n",
    "  1) mtcars      (response: mpg)\n",
    "  2) airquality  (response: Ozone)\n",
    "  3) iris        (response: Sepal.Length)\n",
    "  4) my own CSV file\n", sep = "")
choice <- ask("Your choice [1-4] (default 1): ", "1")

example <- NULL
if (choice %in% names(examples)) {
  example <- examples[[choice]]
  dat     <- example$data
  cat("Loaded dataset:", example$name, "-", nrow(dat), "rows,", ncol(dat), "columns\n")
} else {
  repeat {
    path <- ask("Path to your CSV file: ", "")
    if (file.exists(path)) {
      dat <- tryCatch(read.csv(path, stringsAsFactors = TRUE), error = function(e) NULL)
      if (!is.null(dat)) break
    }
    cat("  Could not read that file. Try again.\n")
  }
  cat("Loaded:", nrow(dat), "rows,", ncol(dat), "columns\n")
}
cat("Columns:", paste(names(dat), collapse = ", "), "\n")

# ---------------------------- Step 2: response -------------------------------
repeat {
  default_y <- if (!is.null(example)) example$y else ""
  resp <- ask(sprintf("Response variable%s: ",
                      if (default_y != "") paste0(" (default ", default_y, ")") else ""),
              default_y)
  if (resp %in% names(dat) && is.numeric(dat[[resp]])) break
  cat("  '", resp, "' must be a numeric column in the data.\n", sep = "")
}

# ---------------------------- Step 3: candidate models -----------------------
header("DEFINE CANDIDATE MODELS")
cat("Type the right-hand side of each model, e.g.   wt + hp\n",
    "(or a full formula, e.g.   ", resp, " ~ wt + hp ).\n",
    "Press Enter on an empty line when finished (need at least 2 models).\n", sep = "")
if (!is.null(example))
  cat("Type  e  to use the built-in example models for this dataset.\n")

formulas <- list()

parse_model <- function(txt) {
  f_txt <- if (grepl("~", txt, fixed = TRUE)) txt else paste(resp, "~", txt)
  f <- tryCatch(as.formula(f_txt), error = function(e) NULL)
  if (is.null(f)) return(list(ok = FALSE, msg = "Could not parse that formula."))
  if (deparse(f[[2]]) != resp)
    return(list(ok = FALSE, msg = paste0("The left-hand side must be '", resp,
                                         "' so all models are comparable.")))
  missing_vars <- setdiff(all.vars(f), names(dat))
  if (length(missing_vars))
    return(list(ok = FALSE, msg = paste("Unknown variable(s):",
                                        paste(missing_vars, collapse = ", "))))
  test <- tryCatch(lm(f, data = dat), error = function(e) NULL)
  if (is.null(test)) return(list(ok = FALSE, msg = "That model could not be fitted."))
  list(ok = TRUE, formula = f)
}

if (DEMO_MODE && !is.null(example)) {
  for (m in example$models) formulas[[length(formulas) + 1]] <- parse_model(m)$formula
  cat("[demo] using example models:\n"); for (m in example$models) cat("   ", m, "\n")
} else {
  repeat {
    i   <- length(formulas) + 1
    txt <- ask(sprintf("Model M%d: ", i), "")
    if (txt == "") {
      if (length(formulas) >= 2) break
      cat("  Please enter at least 2 models.\n"); next
    }
    if (tolower(txt) == "e" && !is.null(example)) {
      formulas <- lapply(example$models, function(m) parse_model(m)$formula)
      cat("  Using example models:\n"); for (m in example$models) cat("    ", m, "\n")
      break
    }
    res <- parse_model(txt)
    if (res$ok) formulas[[i]] <- res$formula else cat("  ", res$msg, "\n")
  }
}
names(formulas) <- paste0("M", seq_along(formulas))

# ---------------------------- Step 4: settings -------------------------------
header("SETTINGS")
alpha <- ask_number("Significance level for F-tests (default 0.05): ", 0.05, 0.0001, 0.5)
k     <- ask_number("Number of CV folds (default 10): ", 10, 2, 100)
reps  <- ask_number("Number of CV repeats (default 5): ", 5, 1, 100)
seed  <- ask_number("Random seed (default 123): ", 123)
set.seed(seed)

# Use the SAME rows for every model so AIC/BIC/CV are comparable.
used_vars <- unique(unlist(lapply(formulas, all.vars)))
dat_cc    <- na.omit(dat[, used_vars, drop = FALSE])
n_dropped <- nrow(dat) - nrow(dat_cc)
cat("\nRows used:", nrow(dat_cc), "of", nrow(dat))
if (n_dropped > 0) cat(" (", n_dropped, " rows with missing values dropped)", sep = "")
cat("\n")
k <- min(k, nrow(dat_cc))

# ---------------------------- Core functions ---------------------------------
cv_rmse <- function(formula, data, k, reps) {
  n <- nrow(data)
  fold_rmse <- numeric(0)
  for (r in seq_len(reps)) {
    folds <- sample(rep(seq_len(k), length.out = n))
    for (i in seq_len(k)) {
      train <- data[folds != i, , drop = FALSE]
      test  <- data[folds == i, , drop = FALSE]
      fit   <- tryCatch(lm(formula, data = train), error = function(e) NULL)
      if (is.null(fit)) next
      pred  <- tryCatch(suppressWarnings(predict(fit, newdata = test)),
                        error = function(e) rep(NA_real_, nrow(test)))
      actual <- eval(formula[[2]], test)
      err <- actual - pred
      if (all(is.na(err))) next
      fold_rmse <- c(fold_rmse, sqrt(mean(err^2, na.rm = TRUE)))
    }
  }
  c(mean = mean(fold_rmse), se = sd(fold_rmse) / sqrt(length(fold_rmse)))
}

# Standardise term labels so "a:b" and "b:a" match.
norm_terms <- function(f) {
  labs <- attr(terms(f), "term.labels")
  vapply(labs, function(l) paste(sort(strsplit(l, ":", fixed = TRUE)[[1]]),
                                 collapse = ":"), character(1), USE.NAMES = FALSE)
}

is_nested <- function(f_small, f_large) {
  ts <- norm_terms(f_small); tl <- norm_terms(f_large)
  length(ts) < length(tl) && all(ts %in% tl)
}

# ---------------------------- Step 5: fit models -----------------------------
fits <- lapply(formulas, function(f) lm(f, data = dat_cc))

header("1) FIT STATISTICS & CROSS-VALIDATION")
cat("Running ", reps, " x ", k, "-fold cross-validation...\n", sep = "")

cv <- t(sapply(formulas, cv_rmse, data = dat_cc, k = k, reps = reps))

tab <- data.frame(
  Model     = names(fits),
  Params    = sapply(fits, function(m) length(coef(m))),
  AdjR2     = sapply(fits, function(m) summary(m)$adj.r.squared),
  AIC       = sapply(fits, AIC),
  BIC       = sapply(fits, BIC),
  CV_RMSE   = cv[, "mean"],
  CV_SE     = cv[, "se"],
  row.names = NULL
)

cat("\nModel definitions:\n")
for (nm in names(formulas)) cat(sprintf("  %-4s %s\n", nm, deparse(formulas[[nm]])))

cat("\nComparison table (higher AdjR2 is better; lower AIC/BIC/CV_RMSE is better):\n")
print(format(tab, digits = 4, nsmall = 3), row.names = FALSE)

cat("\nBest by each criterion:\n")
cat("  Adjusted R2 :", tab$Model[which.max(tab$AdjR2)],  "\n")
cat("  AIC         :", tab$Model[which.min(tab$AIC)],    "\n")
cat("  BIC         :", tab$Model[which.min(tab$BIC)],    "\n")
cat("  CV RMSE     :", tab$Model[which.min(tab$CV_RMSE)],"\n")

# ---------------------------- Step 6: nested F-tests -------------------------
header("2) NESTED F-TESTS")
pairs <- list()
nms <- names(formulas)
for (a in nms) for (b in nms) {
  if (a != b && is_nested(formulas[[a]], formulas[[b]]))
    pairs[[length(pairs) + 1]] <- c(small = a, large = b)
}

ftests <- data.frame()
if (length(pairs) == 0) {
  cat("No pair of candidate models is nested (one model's terms contained in the\n",
      "other's), so F-tests do not apply. Rely on AIC/BIC/CV below.\n", sep = "")
} else {
  cat("H0: the extra terms in the larger model add nothing (smaller model is enough).\n",
      "Reject H0 (p < ", alpha, ") => keep the larger model.\n\n", sep = "")
  for (p in pairs) {
    an <- anova(fits[[p["small"]]], fits[[p["large"]]])
    pv <- an$`Pr(>F)`[2]
    ftests <- rbind(ftests, data.frame(
      Smaller = p["small"], Larger = p["large"],
      Df_diff = an$Df[2], F = an$F[2], p_value = pv,
      Decision = ifelse(pv < alpha, "Larger is better", "Smaller is enough"),
      row.names = NULL
    ))
  }
  print(format(ftests, digits = 4), row.names = FALSE)
}

# ---------------------------- Step 7: recommendation -------------------------
header("3) RECOMMENDATION")

rank_tab <- data.frame(
  Model = tab$Model,
  r_adj = rank(-tab$AdjR2,  ties.method = "min"),
  r_aic = rank(tab$AIC,     ties.method = "min"),
  r_bic = rank(tab$BIC,     ties.method = "min"),
  r_cv  = rank(tab$CV_RMSE, ties.method = "min")
)
rank_tab$MeanRank <- rowMeans(rank_tab[, c("r_adj", "r_aic", "r_bic", "r_cv")])

cat("Rank of each model on each criterion (1 = best):\n")
print(format(rank_tab, digits = 3), row.names = FALSE)

# Step A: best average rank (ties -> lower CV RMSE, then fewer parameters)
ord <- order(rank_tab$MeanRank, tab$CV_RMSE, tab$Params)
winner <- tab$Model[ord[1]]
cat("\nStep A - Best overall rank across the four criteria:", winner, "\n")

# Step B: parsimony check using nested F-tests + 1-SE rule on CV RMSE
best_cv_row <- which.min(tab$CV_RMSE)
cv_limit    <- tab$CV_RMSE[best_cv_row] + tab$CV_SE[best_cv_row]
final       <- winner
reason      <- "It has the best average rank across adjusted R2, AIC, BIC and CV RMSE."

if (nrow(ftests) > 0) {
  simpler <- ftests[ftests$Larger == winner & ftests$p_value >= alpha, , drop = FALSE]
  if (nrow(simpler) > 0) {
    simpler <- simpler[tab$CV_RMSE[match(simpler$Smaller, tab$Model)] <= cv_limit, , drop = FALSE]
  }
  if (nrow(simpler) > 0) {
    cand <- simpler$Smaller
    pick <- cand[order(tab$Params[match(cand, tab$Model)],
                       tab$CV_RMSE[match(cand, tab$Model)])][1]
    cat("Step B - ", pick, " is nested in ", winner,
        ", the F-test finds no significant gain from the extra terms,\n",
        "         and its CV RMSE is within 1 SE of the best. Prefer the simpler model.\n", sep = "")
    final  <- pick
    reason <- paste0("It is simpler than ", winner, " and not significantly worse ",
                     "(F-test p >= ", alpha, ", CV RMSE within 1 SE of the best).")
  } else {
    cat("Step B - No simpler nested model is statistically and predictively equivalent. Keeping",
        winner, "\n")
  }
} else {
  cat("Step B - No nested pairs, so no F-test parsimony check was possible.\n")
}

final_row <- tab[tab$Model == final, ]
line("-")
cat("RECOMMENDED FINAL MODEL:", final, "\n")
cat("Formula   :", deparse(formulas[[final]]), "\n")
cat("Why       :", reason, "\n")
cat(sprintf("Metrics   : AdjR2 = %.3f | AIC = %.1f | BIC = %.1f | CV RMSE = %.3f (SE %.3f)\n",
            final_row$AdjR2, final_row$AIC, final_row$BIC,
            final_row$CV_RMSE, final_row$CV_SE))
line("-")

cat("\nCoefficients of the recommended model:\n")
print(round(summary(fits[[final]])$coefficients, 4))

cat("\nNotes:\n",
    " * Rankings are a guide, not a rule: BIC favours simpler models, AIC and CV favour\n",
    "   prediction, and F-tests only apply to nested models.\n",
    " * Always check residual plots (plot(model)) before trusting the final model.\n",
    " * Re-run with another seed to confirm the CV-based choice is stable.\n", sep = "")
invisible(NULL)