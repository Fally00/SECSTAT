# model_comparison.R - compare_models(models, data, response, folds = 5, seed)
# models: NAMED list of fitted lm models (all fitted on the same data).
# Returns a data.frame: model, adj_r_squared, aic, bic, nested_test_p_value, cv_rmse.
# nested_test_p_value: F-test against the largest smaller model nested in it, else NA.

compare_models <- function(models, data, response, folds = 5, seed) {
  if (!is.list(models) || length(models) < 2) stop("`models` must be a list of at least 2 fitted models")
  if (!all(vapply(models, inherits, logical(1), what = "lm"))) stop("every model must be a fitted lm model")
  if (is.null(names(models)) || any(names(models) == "")) names(models) <- paste0("model_", seq_along(models))
  if (missing(seed) || is.null(seed)) stop("`seed` is required")
  if (!is.data.frame(data)) stop("`data` must be a data frame")
  if (!response %in% names(data)) stop("response not found in data: ", response)
  n <- nrow(data)
  if (any(vapply(models, stats::nobs, numeric(1)) != n)) {
    stop("all models must be fitted on the same data (same number of rows)")
  }
  folds <- suppressWarnings(as.integer(folds))
  if (is.na(folds) || folds < 2 || folds > n) stop("folds must be an integer between 2 and the number of rows")

  set.seed(as.integer(seed))
  fold_id <- sample(rep(seq_len(folds), length.out = n))

  cv_rmse <- function(model) {
    form <- stats::formula(model)
    sq <- numeric(0)
    for (k in seq_len(folds)) {
      train <- data[fold_id != k, , drop = FALSE]
      test <- data[fold_id == k, , drop = FALSE]
      fit <- stats::lm(form, data = train)
      pred <- stats::predict(fit, newdata = test)
      sq <- c(sq, (test[[response]] - pred)^2)
    }
    sqrt(mean(sq))
  }

  # small is nested in large when small's fitted values lie in large's column space
  is_nested <- function(small, large) {
    Xs <- stats::model.matrix(small)
    Xl <- stats::model.matrix(large)
    if (ncol(Xl) <= ncol(Xs)) return(FALSE)
    max(abs(stats::lm.fit(Xl, Xs)$residuals)) < 1e-6 * max(abs(Xs))
  }

  nested_p <- function(i) {
    candidates <- setdiff(seq_along(models), i)
    candidates <- candidates[vapply(candidates, function(j) is_nested(models[[j]], models[[i]]), logical(1))]
    if (length(candidates) == 0) return(NA_real_)
    j <- candidates[which.max(vapply(candidates, function(j) length(stats::coef(models[[j]])), numeric(1)))]
    unname(stats::anova(models[[j]], models[[i]])[2, "Pr(>F)"])
  }

  data.frame(
    model = names(models),
    adj_r_squared = vapply(models, function(m) summary(m)$adj.r.squared, numeric(1)),
    aic = vapply(models, stats::AIC, numeric(1)),
    bic = vapply(models, stats::BIC, numeric(1)),
    nested_test_p_value = vapply(seq_along(models), nested_p, numeric(1)),
    cv_rmse = vapply(models, cv_rmse, numeric(1)),
    row.names = NULL, stringsAsFactors = FALSE
  )
}
