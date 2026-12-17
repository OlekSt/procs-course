# PREDICT: what is printed? (The old handler increments retry_count on every interruption.)
retry_count, threshold = 0, 5
for restart in range(1, 8):
    retry_count += 1
    if retry_count >= threshold:
        print('RetryCountExceeded after restart', restart)
        break
else:
    print('task survived all restarts')
