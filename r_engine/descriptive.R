# Computes descriptive statistics (mean, SD, median, IQR, min, max) for traffic variables overall and across traffic levels.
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
}################الي فوق علشان يشتغل علي VS CODE 
##########################الكود البدايه من هنا #############################
get_mode <- function(x) {
  values <- unique(x)
  freq <- tabulate(match(x, values))
  modes <- values[freq == max(freq)]
  if (length(modes) == length(values)) return(NA)
  modes
}

# --- اختيار طريقة الإدخال (مرة واحدة بدون تكرار) ---
cat("1. Manual Data Input\n")
cat("2. Import Data from CSV\n")
choice <- ask("Choose input method (1 or 2): ")

if (choice == "1") {

  cat("\nEnter your data separated by commas, e.g. 1,2,3\n")
  input <- ask("Data: ")
  parts <- trimws(strsplit(input, ",")[[1]])
  data <- suppressWarnings(as.numeric(parts))

  if (length(data) == 0 || any(is.na(data))) {
    stop("Invalid input: all values must be numbers.")
  }

} else if (choice == "2") {

  if (interactive()) {
    path <- file.choose()
  } else {
    path <- ask("Enter CSV file path: ")
  }

  df <- read.csv(path)
  print(names(df))
  column <- ask("Enter the column name to analyze: ")

  if (!column %in% names(df)) stop("Column not found in CSV file!")
  if (!is.numeric(df[[column]])) stop("Selected column is not numeric!")

  data <- df[[column]]
  data <- data[!is.na(data)]

} else {
  stop("Invalid choice! Please run again and choose 1 or 2.")
}

if (length(data) < 2) stop("Need at least 2 values to compute statistics.")

# --- النتائج ---
cat("\nMean:", mean(data), "\n")
cat("Median:", median(data), "\n")
cat("Mode:", paste(get_mode(data), collapse = ", "), "\n")
cat("Standard Deviation:", sd(data), "\n")
cat("Variance:", var(data), "\n")
cat("Minimum:", min(data), "\n")
cat("Maximum:", max(data), "\n")
cat("Range:", max(data) - min(data), "\n")