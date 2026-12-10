# diagnostics.R - regression_diagnostics(model, data)
# Returns list(residuals, tests, influence). No extra packages needed.
# tests holds: Shapiro-Wilk (normality), Breusch-Pagan (heteroscedasticity) and
# one VIF row per model term (multicollinearity; p_value is NA for VIF).

design_without_intercept <- function(model) {
  X <- stats::model.matrix(model)
  X[, colnames(X) != "(Intercept)", drop = FALSE]
}

vif_values <- function(model) {
  X <- design_without_intercept(model)
  if (ncol(X) < 2) return(numeric(0))
  out <- vapply(seq_len(ncol(X)), function(j) {
    r2 <- summary(stats::lm(X[, j] ~ X[, -j, drop = FALSE]))$r.squared
    1 / (1 - r2)
  }, numeric(1))
  names(out) <- colnames(X)
  out
}

regression_diagnostics <- function(model, data) {
  if (!inherits(model, "lm")) stop("`model` must be a fitted lm model")
  res <- unname(stats::residuals(model))
  n <- length(res)

  residuals_df <- data.frame(observation = seq_len(n),
                             fitted = unname(stats::fitted(model)),
                             residual = res,
                             standardized_residual = unname(stats::rstandard(model)),
                             row.names = NULL)
  influence_df <- data.frame(observation = seq_len(n),
                             leverage = unname(stats::hatvalues(model)),
                             cooks_distance = unname(stats::cooks.distance(model)),
                             row.names = NULL)

  sw <- tryCatch(stats::shapiro.test(res[seq_len(min(n, 5000))]),
                 error = function(e) list(statistic = c(W = NA_real_), p.value = NA_real_))
  tests <- data.frame(test = "Shapiro-Wilk (residual normality)",
                      statistic = unname(sw$statistic), p_value = sw$p.value,
                      stringsAsFactors = FALSE)

  bp <- tryCatch({
    X <- design_without_intercept(model)
    r2 <- res^2
    stat <- n * summary(stats::lm(r2 ~ X))$r.squared
    c(stat, stats::pchisq(stat, df = ncol(X), lower.tail = FALSE))
  }, error = function(e) c(NA_real_, NA_real_))
  tests <- rbind(tests, data.frame(test = "Breusch-Pagan (heteroscedasticity)",
                                   statistic = bp[1], p_value = bp[2],
                                   stringsAsFactors = FALSE))

  v <- tryCatch(vif_values(model), error = function(e) numeric(0))
  if (length(v)) {
    tests <- rbind(tests, data.frame(test = paste("VIF:", names(v)), statistic = unname(v),
                                     p_value = NA_real_, stringsAsFactors = FALSE))
  }
  rownames(tests) <- NULL

  list(residuals = residuals_df, tests = tests, influence = influence_df)
}
