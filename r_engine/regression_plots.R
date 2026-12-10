# regression_plots.R - regression_plot_data(data, model, predictor, response, points = 100)
# Returns a data.frame with columns series ("observed" / "fitted"), x, y.
# The other predictors are held at their mean in the data.

regression_plot_data <- function(data, model, predictor, response, points = 100) {
  if (!inherits(model, "lm")) stop("`model` must be a fitted lm model")
  if (!is.data.frame(data)) stop("`data` must be a data frame")
  points <- suppressWarnings(as.integer(points))
  if (is.na(points) || points < 2) stop("points must be an integer >= 2")
  vars <- setdiff(all.vars(stats::formula(model)), response)
  if (!predictor %in% vars) stop("predictor is not used by this model: ", predictor)
  absent <- setdiff(c(vars, response), names(data))
  if (length(absent)) stop("columns not found in data: ", paste(absent, collapse = ", "))

  x <- data[[predictor]]
  grid <- data.frame(seq(min(x, na.rm = TRUE), max(x, na.rm = TRUE), length.out = points))
  names(grid) <- predictor
  for (v in setdiff(vars, predictor)) grid[[v]] <- mean(data[[v]], na.rm = TRUE)

  fitted_y <- as.numeric(stats::predict(model, newdata = grid))
  rbind(
    data.frame(series = "observed", x = x, y = data[[response]], stringsAsFactors = FALSE),
    data.frame(series = "fitted", x = grid[[predictor]], y = fitted_y, stringsAsFactors = FALSE)
  )
}
