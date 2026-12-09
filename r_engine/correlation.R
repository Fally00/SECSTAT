    # --- قراءة الإدخال: تشتغل في RStudio وفي Rscript ---

if (!interactive()) {
  stdin_con <- file("stdin")
  open(stdin_con)
}

ask <- function(prompt) {
  if (interactive()) {
    readline(prompt)
  } else {
    cat(prompt)
    trimws(readLines(stdin_con, n = 1))
  }
}

# --- Correlation Analysis ---

cat("=================================\n")
cat("       CORRELATION ANALYSIS\n")
cat("=================================\n\n")

cat("1. Manual Data Input\n")
cat("2. Import Data from CSV\n")

choice <- ask("Choose input method (1 or 2): ")


if (choice == "1") {

  cat("\nEnter X values separated by commas (e.g. 1,2,3)\n")
  x_input <- ask("X: ")

  cat("\nEnter Y values separated by commas (e.g. 4,5,6)\n")
  y_input <- ask("Y: ")

  x <- suppressWarnings(as.numeric(trimws(strsplit(x_input, ",")[[1]])))
  y <- suppressWarnings(as.numeric(trimws(strsplit(y_input, ",")[[1]])))

  if (length(x) == 0 || length(y) == 0 ||
      any(is.na(x)) || any(is.na(y))) {
    stop("Invalid input! Enter numbers only.")
  }
#ملف ال excel

} else if (choice == "2") {

  if (interactive()) {
    path <- file.choose()
  } else {
    path <- ask("Enter CSV file path: ")
  }

  df <- read.csv(path)

  cat("\nAvailable Columns:\n")
  print(names(df))

  x_column <- ask("\nEnter X column name: ")
  y_column <- ask("Enter Y column name: ")

  if (!x_column %in% names(df)) {
    stop("X column not found!")
  }

  if (!y_column %in% names(df)) {
    stop("Y column not found!")
  }

  if (!is.numeric(df[[x_column]]) ||
      !is.numeric(df[[y_column]])) {
    stop("Both columns must be numeric!")
  }

  # Remove rows containing missing values
  valid_rows <- complete.cases(df[[x_column]], df[[y_column]])

  x <- df[[x_column]][valid_rows]
  y <- df[[y_column]][valid_rows]

} else {

  stop("Invalid choice! Please choose 1 or 2.")

}

# --- Data Validation ---

if (length(x) != length(y)) {
  stop("X and Y must have the same number of values!")
}

if (length(x) < 2) {
  stop("Need at least 2 pairs of values!")
}

if (length(unique(x)) == 1 || length(unique(y)) == 1) {
  stop("Correlation cannot be calculated when one variable is constant!")
}

# --- بيحسب بقي Correlation ---

result <- cor(x, y, method = "pearson")

# --- Display Results ---

cat("\n=================================\n")
cat("          RESULTS\n")
cat("=================================\n")

cat("Number of pairs:", length(x), "\n")

cat("Correlation Coefficient:",
    round(result, 4), "\n")

if (result > 0) {

  cat("Type: Positive Correlation\n")

} else if (result < 0) {

  cat("Type: Negative Correlation\n")

} else {

  cat("Type: No Linear Correlation\n")

}

# --- Correlation Strength ---

strength <- abs(result)

if (strength < 0.3) {
  cat("Strength: Weak\n")
} else if (strength < 0.7) {
  cat("Strength: Moderate\n")
} else {
  cat("Strength: Strong\n")
}
################الرسمه ########

if (interactive() && .Platform$OS.type == "windows") {
  windows(
    width = 10,
    height = 7,
    title = "Correlation Analysis"
  )
}

plot(
  x, y,
  main = paste("Correlation Analysis (r =", round(result, 4), ")"),
  xlab = "X Variable",
  ylab = "Y Variable",
  pch = 19,
  col = "blue",
  cex = 1.5
)

abline(lm(y ~ x), col = "red", lwd = 3)

grid()

legend(
  "topleft",
  legend = c("Data Points", "Trend Line"),
  col = c("blue", "red"),
  pch = c(19, NA),
  lty = c(NA, 1),
  lwd = c(NA, 2)
)

###############لو الي فوق مشتغلش دا يسيف الصوره لو احتجناها 
# Save plot as PNG image
png("correlation_plot.png", width = 1000, height = 700)

# Scatter Plot
plot(
  x, y,
  main = paste("Correlation Analysis (r =", round(result, 4), ")"),
  xlab = "X Variable",
  ylab = "Y Variable",
  pch = 19,
  col = "blue",
  cex = 1.5
)

# Regression Line
abline(lm(y ~ x), col = "red", lwd = 3)

# Grid
grid()

# Legend
legend(
  "topleft",
  legend = c("Data Points", "Trend Line"),
  col = c("blue", "red"),
  pch = c(19, NA),
  lty = c(NA, 1),
  lwd = c(NA, 2)
)

# Close graphics device and save image
dev.off()

cat("\nGraph saved successfully as correlation_plot.png\n")
cat("Location:", getwd(), "\n")
