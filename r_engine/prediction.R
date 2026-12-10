# prediction.R - predict_response(model, new_data, interval_level = 0.95)
# Returns a data.frame: fitted, lower, upper (prediction interval).
# new_data: one row per scenario, with every predictor of the model.

predict_response <- function(model, new_data, interval_level = 0.95) {
  if (!inherits(model, "lm")) stop("`model` must be a fitted lm model")
  new_data <- as.data.frame(new_data, stringsAsFactors = FALSE)
  if (nrow(new_data) < 1) stop("`new_data` has no rows")
  if (!is.numeric(interval_level) || length(interval_level) != 1 ||
      interval_level <= 0 || interval_level >= 1) {
    stop("`interval_level` must be a number between 0 and 1")
  }
  form <- stats::formula(model)
  needed <- setdiff(all.vars(form), all.vars(form[[2]]))
  absent <- setdiff(needed, names(new_data))
  if (length(absent)) stop("new_data is missing: ", paste(absent, collapse = ", "))
  p <- stats::predict(model, newdata = new_data, interval = "prediction", level = interval_level)
  data.frame(fitted = unname(p[, "fit"]), lower = unname(p[, "lwr"]), upper = unname(p[, "upr"]))
}
